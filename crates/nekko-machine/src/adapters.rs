//! Every GPU Windows runs, for the meters: the integrated one as well as the
//! dedicated one. `nvidia-smi` knows only NVIDIA's cards, and a laptop that
//! switches its dedicated GPU off to save power leaves it nothing to report
//! while the integrated GPU draws the screen.
//!
//! Load and memory are Task Manager's performance counters; DXCore names each
//! adapter and says whether it is integrated. Neither needs admin rights or a
//! process. The counters key adapters by LUID, which changes on every boot and
//! when a GPU comes back, so the names are read again when the set changes.
//!
//! This is for showing, not for placing models: where [`merge`] changes the
//! totals, it keeps the ones placement goes by beside them.

use crate::js_round;
use crate::parse::{GpuDevice, GpuStats, Pool, aggregate};
use std::collections::HashMap;
use std::time::Duration;

const MB: f64 = 1024.0 * 1024.0;
const NVIDIA: u32 = 0x10de;

/// One hardware adapter with its live readings, in bytes and percent.
#[derive(Debug, Clone, PartialEq)]
pub struct Adapter {
    pub name: String,
    pub vendor: u32,
    pub integrated: bool,
    pub dedicated_total: f64,
    pub shared_total: f64,
    pub dedicated_used: f64,
    pub shared_used: f64,
    pub utilization_pct: Option<f64>,
}

impl Adapter {
    /// A dedicated card is measured against its own memory. An integrated GPU
    /// lives in system memory, so what it may borrow and has borrowed counts.
    fn device(&self) -> GpuDevice {
        let (total, used) = if self.integrated {
            (self.dedicated_total + self.shared_total, self.dedicated_used + self.shared_used)
        } else {
            (self.dedicated_total, self.dedicated_used)
        };
        let total_mb = js_round(total / MB);
        let used_mb = js_round(used / MB).min(total_mb);
        GpuDevice {
            name: self.name.clone(),
            total_mb,
            used_mb,
            free_mb: total_mb - used_mb,
            utilization_pct: self.utilization_pct,
            temperature_c: None,
            outside_totals: false,
        }
    }
}

/// The adapter a counter instance belongs to:
/// `pid_12_luid_0x00000000_0x000101E9_phys_0_eng_0_engtype_3D` is `0x101E9`.
pub fn luid_of(instance: &str) -> Option<u64> {
    let (_, rest) = instance.split_once("luid_")?;
    let mut parts = rest.split('_');
    let mut hex = || u32::from_str_radix(parts.next()?.strip_prefix("0x")?, 16).ok();
    let (high, low) = (hex()?, hex()?);
    Some((u64::from(high) << 32) | u64::from(low))
}

/// Each adapter's load as Task Manager shows it: an engine's load is the sum
/// over the processes using it, and the adapter's is its busiest engine's.
pub fn utilization<'a>(readings: impl IntoIterator<Item = (&'a str, f64)>) -> HashMap<u64, f64> {
    let mut engines: HashMap<(u64, &str), f64> = HashMap::new();
    for (instance, pct) in readings {
        let Some(luid) = luid_of(instance) else { continue };
        let Some(at) = instance.find("_phys_") else { continue };
        let sum = engines.entry((luid, &instance[at..])).or_insert(0.0);
        if pct.is_finite() && pct > 0.0 {
            *sum += pct;
        }
    }
    let mut out: HashMap<u64, f64> = HashMap::new();
    for ((luid, _), pct) in engines {
        let busiest = out.entry(luid).or_insert(0.0);
        *busiest = busiest.max(pct.min(100.0));
    }
    out
}

/// `base` (the probe models are placed by) with what Windows adds: the load of
/// a device that had none, every adapter it did not list, and which GPUs are
/// integrated. Without a `base` the adapters are the whole reading, with
/// source `windows`.
///
/// Dedicated cards come first and make the totals. An integrated GPU beside
/// one is marked `outside_totals`, since its memory is borrowed from the
/// system; alone, it makes the totals as memory shared with the CPU. Where
/// that leaves other totals than `base` had (the engine lists some integrated
/// GPUs as cards), `placement` keeps the ones of `base`.
pub fn merge(base: Option<GpuStats>, adapters: &[Adapter]) -> Option<GpuStats> {
    // No DXCore information to add. Keep the original memory pool (e.g. Apple unified memory).
    if adapters.is_empty() {
        return base;
    }
    let source = base.as_ref().map_or("windows", |b| b.source);
    // Each device and whether it is integrated; a base device is a card until DXCore says otherwise.
    let mut devices: Vec<(GpuDevice, bool)> =
        base.iter().flat_map(|b| &b.devices).map(|d| (d.clone(), false)).collect();
    let mut free = vec![true; devices.len()];
    let mut unlisted = Vec::new();
    for adapter in adapters {
        match (0..free.len()).find(|&i| free[i] && devices[i].0.name.eq_ignore_ascii_case(&adapter.name)) {
            Some(i) => claim(&mut devices[i], &mut free[i], adapter),
            None => unlisted.push(adapter),
        }
    }
    for adapter in unlisted {
        // nvidia-smi lists every NVIDIA card, so one it names differently is not another card.
        if source == "nvidia-smi" && adapter.vendor == NVIDIA {
            continue;
        }
        // Nor is a card the engine names differently but measures the same.
        let device = adapter.device();
        let same = |d: &GpuDevice| (d.total_mb - device.total_mb).abs() <= device.total_mb * 0.05;
        let renamed = (source == "llama-server" && !adapter.integrated)
            .then(|| (0..free.len()).find(|&i| free[i] && same(&devices[i].0)))
            .flatten();
        match renamed {
            Some(i) => claim(&mut devices[i], &mut free[i], adapter),
            None => devices.push((device, adapter.integrated)),
        }
    }

    let (integrated, cards): (Vec<_>, Vec<_>) = devices.into_iter().partition(|(_, integrated)| *integrated);
    let list = |devices: Vec<(GpuDevice, bool)>| devices.into_iter().map(|(d, _)| d).collect::<Vec<_>>();
    let mut stats = if cards.is_empty() {
        aggregate(source, list(integrated), true)?
    } else {
        let mut stats = aggregate(source, list(cards), false)?;
        stats.devices.extend(list(integrated).into_iter().map(|d| GpuDevice { outside_totals: true, ..d }));
        stats
    };
    stats.placement = base
        .filter(|b| (b.unified, b.total_mb, b.used_mb) != (stats.unified, stats.total_mb, stats.used_mb))
        .map(|b| Pool { total_mb: b.total_mb, used_mb: b.used_mb, free_mb: b.free_mb });
    Some(stats)
}

fn claim(device: &mut (GpuDevice, bool), free: &mut bool, adapter: &Adapter) {
    *free = false;
    device.0.utilization_pct = device.0.utilization_pct.or(adapter.utilization_pct);
    device.1 = adapter.integrated;
}

/// When to ask DXCore again after it could not describe every adapter: soon at
/// first, then ever less often, since an old Windows never will.
pub fn retry_delay(failures: u32) -> Duration {
    Duration::from_secs(5 << failures.saturating_sub(1).min(6))
}

#[cfg(windows)]
pub use windows_probe::Sampler;

#[cfg(windows)]
mod windows_probe {
    use super::{Adapter, luid_of, retry_delay, utilization};
    use crate::procstats::instances;
    use std::collections::{BTreeSet, HashMap};
    use std::ffi::c_void;
    use std::time::{Duration, Instant};
    use windows::Win32::Foundation::LUID;
    use windows::Win32::Graphics::DXCore::{
        DXCORE_ADAPTER_ATTRIBUTE_D3D11_GRAPHICS, DXCoreAdapterProperty, DXCoreHardwareID, DedicatedAdapterMemory,
        DriverDescription, HardwareID, IDXCoreAdapter, IDXCoreAdapterFactory, IDXCoreAdapterList, InstanceLuid,
        IsHardware, IsIntegrated, SharedSystemMemory,
    };
    use windows::core::{GUID, HRESULT, Interface};
    use windows_sys::Win32::System::LibraryLoader::{GetProcAddress, LOAD_LIBRARY_SEARCH_SYSTEM32, LoadLibraryExW};
    use windows_sys::Win32::System::Performance::{
        PdhAddEnglishCounterW, PdhCloseQuery, PdhCollectQueryData, PdhOpenQueryW,
    };

    /// Load is a rate between two collections: past this gap the last one is
    /// too old, and the first reading is taken over a short window instead.
    const STALE: Duration = Duration::from_secs(30);
    const PRIME: Duration = Duration::from_millis(200);

    /// What DXCore says of an adapter, which does not change while it is there.
    struct Facts {
        name: String,
        vendor: u32,
        integrated: bool,
        dedicated: f64,
        shared: f64,
    }

    /// The open counters, and the adapters behind the LUIDs they last named.
    #[derive(Default)]
    pub struct Sampler {
        query: Option<Query>,
        last: Option<Instant>,
        luids: BTreeSet<u64>,
        facts: Vec<(u64, Facts)>,
        /// Readings of `luids` DXCore could not complete, and when to try again.
        failures: u32,
        retry_at: Option<Instant>,
    }

    impl Sampler {
        /// Every hardware adapter now. Blocks for [`PRIME`] on the first reading.
        pub fn read(&mut self) -> Vec<Adapter> {
            if self.query.is_none() {
                self.query = Query::open();
                self.last = None;
            }
            let Some(query) = &self.query else { return Vec::new() };
            if self.last.is_none_or(|t| t.elapsed() > STALE) {
                query.collect();
                std::thread::sleep(PRIME);
            }
            if !query.collect() {
                self.last = None;
                return Vec::new();
            }
            self.last = Some(Instant::now());

            let by_adapter = |counter| {
                let mut out: HashMap<u64, f64> = HashMap::new();
                for (name, bytes) in instances(counter) {
                    if let Some(luid) = luid_of(&name) {
                        *out.entry(luid).or_insert(0.0) += bytes.max(0.0);
                    }
                }
                out
            };
            let dedicated = by_adapter(query.dedicated);
            let shared = by_adapter(query.shared);
            let engines = instances(query.engines);
            let load = utilization(engines.iter().map(|(n, v)| (n.as_str(), *v)));

            let luids: BTreeSet<u64> = dedicated.keys().chain(shared.keys()).copied().collect();
            let changed = luids != self.luids;
            if changed || self.retry_at.is_some_and(|at| Instant::now() >= at) {
                let (facts, complete) = list();
                // A retry that fails harder than the last one keeps what is known.
                if changed || facts.len() >= self.facts.len() {
                    self.facts = facts;
                }
                self.failures = if complete {
                    0
                } else if changed {
                    1
                } else {
                    self.failures + 1
                };
                self.retry_at = (!complete).then(|| Instant::now() + retry_delay(self.failures));
                self.luids = luids;
            }
            self.facts
                .iter()
                .filter(|(luid, _)| self.luids.contains(luid))
                .map(|(luid, f)| Adapter {
                    name: f.name.clone(),
                    vendor: f.vendor,
                    integrated: f.integrated,
                    dedicated_total: f.dedicated,
                    shared_total: f.shared,
                    dedicated_used: dedicated.get(luid).copied().unwrap_or(0.0),
                    shared_used: shared.get(luid).copied().unwrap_or(0.0),
                    utilization_pct: load.get(luid).map(|p| p.round()),
                })
                .collect()
        }
    }

    struct Query {
        query: *mut c_void,
        engines: *mut c_void,
        dedicated: *mut c_void,
        shared: *mut c_void,
    }

    // SAFETY: PDH handles may be used from any thread; the sampler is only
    // touched under its owner's lock.
    unsafe impl Send for Query {}

    impl Drop for Query {
        fn drop(&mut self) {
            // SAFETY: a query handle we opened and close once.
            unsafe { PdhCloseQuery(self.query) };
        }
    }

    impl Query {
        fn open() -> Option<Self> {
            let null = std::ptr::null_mut();
            let mut q = Self { query: null, engines: null, dedicated: null, shared: null };
            // SAFETY: out-pointers to locals and NUL-terminated paths. `q` is
            // dropped, closing the query, only once it is open.
            unsafe {
                if PdhOpenQueryW(std::ptr::null(), 0, &mut q.query) != 0 {
                    std::mem::forget(q);
                    return None;
                }
                let query = q.query;
                let add = |path: &str, counter: &mut *mut c_void| {
                    let wide: Vec<u16> = path.encode_utf16().chain([0]).collect();
                    PdhAddEnglishCounterW(query, wide.as_ptr(), 0, counter) == 0
                };
                let (mut engines, mut dedicated, mut shared) = (null, null, null);
                let added = add("\\GPU Engine(*)\\Utilization Percentage", &mut engines)
                    && add("\\GPU Adapter Memory(*)\\Dedicated Usage", &mut dedicated)
                    && add("\\GPU Adapter Memory(*)\\Shared Usage", &mut shared);
                (q.engines, q.dedicated, q.shared) = (engines, dedicated, shared);
                added.then_some(q)
            }
        }

        fn collect(&self) -> bool {
            // SAFETY: a query we own.
            unsafe { PdhCollectQueryData(self.query) == 0 }
        }
    }

    /// DXCore's factory. Loaded by hand: Windows before 10 version 2004 has no
    /// `dxcore.dll`, and linking to it would keep the daemon from starting there.
    fn factory() -> Option<IDXCoreAdapterFactory> {
        type Create = unsafe extern "system" fn(*const GUID, *mut *mut c_void) -> HRESULT;
        let dll: Vec<u16> = "dxcore.dll\0".encode_utf16().collect();
        // SAFETY: a system DLL, never unloaded; `Create` is the documented
        // signature, and the pointer it returns is ours to release.
        unsafe {
            let module = LoadLibraryExW(dll.as_ptr(), std::ptr::null_mut(), LOAD_LIBRARY_SEARCH_SYSTEM32);
            if module.is_null() {
                return None;
            }
            let create = GetProcAddress(module, c"DXCoreCreateAdapterFactory".as_ptr().cast())?;
            let create: Create = std::mem::transmute(create);
            let mut raw = std::ptr::null_mut();
            create(&IDXCoreAdapterFactory::IID, &mut raw).ok().ok()?;
            (!raw.is_null()).then(|| IDXCoreAdapterFactory::from_raw(raw))
        }
    }

    /// The hardware adapters that draw (no software renderer, no NPU), by LUID,
    /// and whether DXCore described every one of them.
    fn list() -> (Vec<(u64, Facts)>, bool) {
        let Some(factory) = factory() else { return (Vec::new(), false) };
        // SAFETY: COM calls on interfaces we hold.
        unsafe {
            let Ok(list) = factory.CreateAdapterList::<IDXCoreAdapterList>(&[DXCORE_ADAPTER_ATTRIBUTE_D3D11_GRAPHICS])
            else {
                return (Vec::new(), false);
            };
            let (mut found, mut complete) = (Vec::new(), true);
            for i in 0..list.GetAdapterCount() {
                match list.GetAdapter(i).ok().and_then(|a: IDXCoreAdapter| describe(&a)) {
                    Some(Described::Hardware(luid, facts)) => found.push((luid, facts)),
                    Some(Described::Software) => {}
                    None => complete = false,
                }
            }
            (found, complete)
        }
    }

    enum Described {
        Hardware(u64, Facts),
        Software,
    }

    /// `None` when a property could not be read.
    fn describe(adapter: &IDXCoreAdapter) -> Option<Described> {
        // SAFETY: each property is read as the type DXCore documents for it;
        // the booleans are one byte.
        unsafe {
            if property::<u8>(adapter, IsHardware)? == 0 {
                return Some(Described::Software);
            }
            let luid: LUID = property(adapter, InstanceLuid)?;
            let id: DXCoreHardwareID = property(adapter, HardwareID)?;
            let facts = Facts {
                name: description(adapter)?,
                vendor: id.vendorID,
                integrated: property::<u8>(adapter, IsIntegrated)? != 0,
                dedicated: property::<u64>(adapter, DedicatedAdapterMemory)? as f64,
                shared: property::<u64>(adapter, SharedSystemMemory)? as f64,
            };
            Some(Described::Hardware((u64::from(luid.HighPart as u32) << 32) | u64::from(luid.LowPart), facts))
        }
    }

    /// # Safety
    /// `T` must be the plain type DXCore documents for the property.
    unsafe fn property<T: Default>(adapter: &IDXCoreAdapter, which: DXCoreAdapterProperty) -> Option<T> {
        let mut value = T::default();
        // SAFETY: the buffer is a `T` of the size passed.
        unsafe { adapter.GetProperty(which, size_of::<T>(), (&raw mut value).cast()) }.ok()?;
        Some(value)
    }

    /// The adapter's name, a NUL-terminated UTF-8 string.
    fn description(adapter: &IDXCoreAdapter) -> Option<String> {
        // SAFETY: the buffer has the size DXCore asked for.
        let bytes = unsafe {
            let mut buf = vec![0u8; adapter.GetPropertySize(DriverDescription).ok()?];
            adapter.GetProperty(DriverDescription, buf.len(), buf.as_mut_ptr().cast()).ok()?;
            buf
        };
        let end = bytes.iter().position(|b| *b == 0).unwrap_or(bytes.len());
        let name = String::from_utf8_lossy(&bytes[..end]).trim().to_string();
        (!name.is_empty()).then_some(name)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parse::parse_nvidia_smi;

    const GB: f64 = 1024.0 * MB;

    fn arc() -> Adapter {
        Adapter {
            name: "Intel(R) Arc(TM) 140T GPU (16GB)".into(),
            vendor: 0x8086,
            integrated: true,
            dedicated_total: 0.0,
            shared_total: 18.0 * GB,
            dedicated_used: 0.0,
            shared_used: 3.0 * GB,
            utilization_pct: Some(48.0),
        }
    }

    fn rtx() -> Adapter {
        Adapter {
            name: "NVIDIA GeForce RTX 5070 Ti Laptop GPU".into(),
            vendor: NVIDIA,
            integrated: false,
            dedicated_total: 12.0 * GB,
            shared_total: 18.0 * GB,
            dedicated_used: 2.0 * GB,
            shared_used: GB,
            utilization_pct: Some(7.0),
        }
    }

    #[test]
    fn reads_the_luid_of_a_counter_instance() {
        assert_eq!(luid_of("pid_12_luid_0x00000000_0x000101E9_phys_0_eng_0_engtype_3D"), Some(0x101e9));
        assert_eq!(luid_of("luid_0x00000001_0x0000000a_phys_0"), Some(0x1_0000_000a));
        assert_eq!(luid_of("_Total"), None);
        assert_eq!(luid_of("luid_0xzz_0x1_phys_0"), None);
    }

    #[test]
    fn an_adapter_is_as_busy_as_its_busiest_engine_over_all_processes() {
        let got = utilization([
            ("pid_1_luid_0x0_0x1_phys_0_eng_0_engtype_3D", 30.0),
            ("pid_2_luid_0x0_0x1_phys_0_eng_0_engtype_3D", 18.0),
            ("pid_1_luid_0x0_0x1_phys_0_eng_1_engtype_Copy", 40.0),
            ("pid_1_luid_0x0_0x2_phys_0_eng_0_engtype_3D", 0.0),
            ("pid_1_luid_0x0_0x3_phys_0_eng_0_engtype_3D", 80.0),
            ("pid_2_luid_0x0_0x3_phys_0_eng_0_engtype_3D", 90.0),
            ("_Total", 99.0),
        ]);
        assert_eq!(got, HashMap::from([(1, 48.0), (2, 0.0), (3, 100.0)]));
    }

    #[test]
    fn a_laptop_with_its_dedicated_gpu_off_reads_the_integrated_one() {
        let got = merge(None, &[arc()]).unwrap();
        assert_eq!((got.source, got.unified), ("windows", true));
        assert_eq!((got.total_mb, got.used_mb), (18.0 * 1024.0, 3.0 * 1024.0));
        assert_eq!(got.devices[0].utilization_pct, Some(48.0));
        assert!(!got.devices[0].outside_totals);
        assert_eq!(merge(None, &[]), None);
    }

    #[test]
    fn both_gpus_read_without_adding_borrowed_memory_to_vram() {
        let base =
            parse_nvidia_smi("NVIDIA GeForce RTX 5070 Ti Laptop GPU, 12227, 2048, 10179, 5, 51").expect("a reading");
        let got = merge(Some(base.clone()), &[arc(), rtx()]).unwrap();
        assert_eq!(got.devices.len(), 2);
        assert_eq!(got.devices[0], base.devices[0], "nvidia-smi's own reading wins");
        assert!(got.devices[1].outside_totals);
        assert_eq!(got.devices[1].utilization_pct, Some(48.0));
        assert_eq!((got.source, got.total_mb, got.used_mb), (base.source, base.total_mb, base.used_mb));
        let text = got.to_value();
        assert_eq!(text["devices"][1]["outsideTotals"], true);
        assert!(text["devices"][0].get("outsideTotals").is_none());

        // Without nvidia-smi the card still comes first and alone makes the totals.
        let got = merge(None, &[arc(), rtx()]).unwrap();
        assert_eq!((got.unified, got.total_mb), (false, 12.0 * 1024.0));
        assert_eq!(got.devices.iter().map(|d| d.outside_totals).collect::<Vec<_>>(), [false, true]);
    }

    #[test]
    fn no_adapters_preserves_unified_memory() {
        let mut base = merge(None, &[arc()]).unwrap();
        base.source = "ioreg";
        assert!(base.unified);
        assert_eq!(merge(Some(base.clone()), &[]), Some(base));
    }

    #[test]
    fn fills_in_a_missing_load_and_never_lists_an_nvidia_card_twice() {
        let listed = crate::parse::parse_list_devices("  Vulkan0: AMD Radeon RX 7900 XTX (24560 MiB, 20000 MiB free)");
        let base = crate::parse::listed_to_stats(&listed).unwrap();
        let radeon = Adapter { name: "AMD Radeon RX 7900 XTX".into(), vendor: 0x1002, ..rtx() };
        let got = merge(Some(base), &[radeon]).unwrap();
        assert_eq!((got.devices.len(), got.devices[0].utilization_pct), (1, Some(7.0)));

        let base = parse_nvidia_smi("RTX 5070 Ti, 12227, 2048, 10179, 5, 51").unwrap();
        assert_eq!(merge(Some(base), &[rtx()]).unwrap().devices.len(), 1);
    }

    #[test]
    fn an_integrated_gpu_the_engine_lists_as_a_card_is_not_vram() {
        let text = "  Vulkan0: Intel(R) Arc(TM) 140T GPU (16GB) (18476 MiB, 16000 MiB free)\n  Vulkan1: NVIDIA GeForce RTX 5070 Ti Laptop GPU (12227 MiB, 10000 MiB free)";
        let listed = crate::parse::parse_list_devices(text);
        let base = crate::parse::listed_to_stats(&listed).unwrap();
        let got = merge(Some(base.clone()), &[arc(), rtx()]).unwrap();
        assert_eq!((got.source, got.unified, got.total_mb, got.used_mb), ("llama-server", false, 12227.0, 2227.0));
        assert_eq!(got.devices.iter().map(|d| d.outside_totals).collect::<Vec<_>>(), [false, true], "the card first");
        assert_eq!(got.devices[1].utilization_pct, Some(48.0));
        // Models are still placed by what the engine said.
        assert_eq!(got.placement, Some(Pool { total_mb: 30703.0, used_mb: 4703.0, free_mb: 26000.0 }));
        assert_eq!(got.to_value()["placement"]["totalMB"], 30703);

        let alone = merge(crate::parse::listed_to_stats(&listed[..1]), &[arc()]).unwrap();
        assert!(alone.unified && !alone.devices[0].outside_totals);
        assert!(alone.placement.is_some(), "placement does not see shared memory");

        // Without DXCore the engine's reading stands as it was.
        assert_eq!(merge(Some(base.clone()), &[]), Some(base));
    }

    #[test]
    fn a_second_dedicated_card_counts_as_vram() {
        let base = parse_nvidia_smi("NVIDIA GeForce RTX 4090, 24564, 2048, 22516, 5, 51").unwrap();
        let radeon = Adapter {
            name: "AMD Radeon RX 7900 XTX".into(),
            vendor: 0x1002,
            dedicated_total: 24.0 * GB,
            dedicated_used: GB,
            ..rtx()
        };
        let got = merge(Some(base), &[radeon]).unwrap();
        assert_eq!((got.devices.len(), got.total_mb, got.used_mb), (2, 24564.0 + 24576.0, 3072.0));
        assert!(got.devices.iter().all(|d| !d.outside_totals));
        assert_eq!(got.placement.map(|p| p.total_mb), Some(24564.0));
    }

    #[test]
    fn a_card_the_engine_names_differently_is_listed_once() {
        let listed = crate::parse::parse_list_devices("  Vulkan0: Radeon 7900 (24560 MiB, 20000 MiB free)");
        let radeon =
            Adapter { name: "AMD Radeon RX 7900 XTX".into(), vendor: 0x1002, dedicated_total: 24.0 * GB, ..rtx() };
        let got = merge(crate::parse::listed_to_stats(&listed), &[radeon]).unwrap();
        assert_eq!((got.devices.len(), got.devices[0].utilization_pct, got.placement), (1, Some(7.0), None));
    }

    #[test]
    fn asks_again_ever_less_often() {
        assert_eq!([1, 2, 3, 7, 99].map(|n| retry_delay(n).as_secs()), [5, 10, 20, 320, 320]);
    }

    /// Any Windows machine, with or without a GPU: plausible readings, never a panic.
    #[cfg(windows)]
    #[test]
    fn reads_this_machine() {
        let mut sampler = Sampler::default();
        sampler.read();
        let started = std::time::Instant::now();
        let got = sampler.read();
        println!("{:?} {got:#?}", started.elapsed());
        for a in got {
            assert!(!a.name.is_empty() && !a.name.contains("Basic Render"), "{a:?}");
            assert!(a.utilization_pct.is_none_or(|p| (0.0..=100.0).contains(&p)), "{a:?}");
        }
    }
}
