//! Nekko's plugin catalog and safety list (#4338), fetched by the engine so
//! the desktop, the CLI and the phones all see the same list.
//!
//! Both live in the `plugins/` folder of `nekko-labs/nekko-agent` and are read
//! from GitHub's raw file server ([`nekko_plugins::catalog::OFFICIAL_FOLDER`]).
//! Tests point the daemon at a loopback server with the `pluginRawUrl` config.
//!
//! - `plugins:catalog(refresh?)` → `{ catalog, fetchedAt, error? }`: the
//!   catalog, fetched at most every 6 hours (or now with `refresh`), kept in
//!   `plugins/catalog-cache.json` for offline use. Each plugin carries
//!   `available` (the release this Nekko Agent installs, if any), `installed`
//!   (the version installed here) and `blocked` (why it is on the safety
//!   list). Offline, the kept copy is returned with `error`.
//!   Each plugin also carries `installs`, how often it was installed from the
//!   catalog as Nekko Cloud counts it (#4931); absent when that isn't known.
//!   Plugins from the community catalog (#4704) are in the same list, marked
//!   `community` with their `author`. There are none until it exists
//!   ([`catalog::COMMUNITY_FOLDER`]), and when it can't be read the list is
//!   Nekko's own.
//! - `plugins:catalogInspect(id)` → what installing the listed release would
//!   do, like `plugins:inspect`, plus `release` (`version`, `commit`). Its
//!   files are fetched one by one at the pinned commit and checked against the
//!   catalog before anything is shown.
//! - `plugins:catalogImage(id, path)` → `{ mime, dataUrl }`: one of the
//!   plugin's listed pictures (its `preview` or one of its `screenshots`),
//!   fetched at the pinned commit, checked against the release's size and
//!   SHA-256 and kept in `plugins/catalog-images/`, like a plugin's other files until it is installed. Any other path is refused.
//! - `plugins:catalogInstall(id, approve?)` → like `plugins:install`, from the
//!   catalog, with the same approval rules. A first install is counted, in the
//!   background, only while Help improve Nekko Agent is on: the plugin's id and
//!   a random id for that one install, so a retry counts once.
//!
//! Everything here is the `plugins` connection of Settings > Connections.
//! - `plugins:refreshKillList()` → `{ generatedAt, blocked }`: fetches the
//!   safety list now. It is also fetched at start and every 6 hours (every 15
//!   minutes after a failure). A plugin on it stops at once: its tools, its
//!   connectors, everything it adds.

use crate::routes::Ctx;
use futures_util::{StreamExt, TryStreamExt, stream};
use nekko_plugins::catalog::{self, Catalog, CatalogEntry, OFFICIAL_FOLDER, RAW_BASE, Release, ReleaseFile};
use nekko_plugins::kill_list::MAX_KILL_LIST_BYTES;
use nekko_plugins::{Package, Store};
use serde_json::{Value, json};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::Duration;

pub const CHANNELS: &[&str] = &[
    "plugins:catalog",
    "plugins:catalogInspect",
    "plugins:catalogImage",
    "plugins:catalogInstall",
    "plugins:refreshKillList",
];

/// How old the kept catalog may be before it is fetched again, and how often the safety list is.
const REFRESH: Duration = Duration::from_secs(6 * 60 * 60);
/// How soon a failed safety list fetch is tried again.
const RETRY: Duration = Duration::from_secs(15 * 60);
/// One request's limit, all of it. A connection that hangs is given up long before, by [`Patience`].
const TIMEOUT: Duration = Duration::from_secs(120);
/// How many of a plugin's files are downloaded at the same time.
const FILES_AT_ONCE: usize = 4;

/// How long a download waits on a connection that hangs, and the pauses before it is tried again.
struct Patience {
    connect: Duration,
    /// No bytes for this long.
    stall: Duration,
    pauses: &'static [Duration],
}
const PATIENCE: Patience = Patience {
    connect: Duration::from_secs(5),
    stall: Duration::from_secs(10),
    pauses: &[Duration::from_millis(500), Duration::from_secs(2)],
};

/// What a download that kept failing says. The desktop shows these two in the person's language
/// (`downloadProblem` in PluginsBrowse.tsx): change both together.
const OFFLINE: &str = "Couldn't reach GitHub. Check your internet connection and try again.";
const GITHUB_DOWN: &str = "GitHub isn't answering right now. Try again in a few minutes.";
const CACHE_FILE: &str = "catalog-cache.json";
const COMMUNITY_CACHE_FILE: &str = "community-cache.json";

/// The connection's id in Settings > Connections.
const CONNECTION: &str = "plugins";
/// How long the page may wait for the install counts, which it can do without.
const COUNTS_TIMEOUT: Duration = Duration::from_secs(5);
const MAX_COUNTS_BYTES: usize = 512 * 1024;

struct Conf {
    raw: String,
    /// Where installs are counted; none in a test that has no stand-in for it.
    counts: Option<String>,
    /// The community catalog's folder, once there is one.
    community: Option<String>,
    app_version: String,
}

static CONF: OnceLock<Conf> = OnceLock::new();

/// Where the raw files are and installs are counted (`pluginRawUrl` and `pluginCountsUrl`, tests only), and this
/// app's version, from the daemon's config.
pub fn configure(raw: Option<String>, counts: Option<String>, community: Option<String>, app_version: String) {
    let community = community.or_else(|| catalog::COMMUNITY_FOLDER.map(String::from));
    let counts = counts.or_else(|| raw.is_none().then(crate::feedback::cloud_url));
    let raw = raw.unwrap_or_else(|| RAW_BASE.to_string()).trim_end_matches('/').to_string();
    let _ = CONF.set(Conf { raw, counts, community, app_version });
}

fn conf() -> &'static Conf {
    CONF.get_or_init(|| Conf {
        raw: RAW_BASE.to_string(),
        counts: None,
        community: None,
        app_version: crate::config::VERSION.to_string(),
    })
}

fn index_url() -> String {
    format!("{}/{OFFICIAL_FOLDER}/index.json", conf().raw)
}

fn kill_list_url() -> String {
    format!("{}/{OFFICIAL_FOLDER}/kill-list.json", conf().raw)
}

fn now_ms() -> i64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_millis() as i64)
}

fn data_dir(ctx: &Ctx) -> PathBuf {
    ctx.profiles.active_stores().1.scope.dir().to_path_buf()
}

fn client(timeout: Duration, patience: &Patience) -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .timeout(timeout)
        .connect_timeout(patience.connect)
        .read_timeout(patience.stall)
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|e| e.to_string())
}

/// Why a download failed: `Passing` may work on another try, `Final` won't.
enum Failure {
    Passing(&'static str),
    Final(String),
}

/// A GET with a size limit, tried again when the connection or GitHub fails for a moment.
/// Redirects are not followed: the files live where the catalog says.
async fn fetch(url: &str, max: usize) -> Result<Vec<u8>, String> {
    fetch_patiently(url, max, &PATIENCE).await
}

async fn fetch_patiently(url: &str, max: usize, patience: &Patience) -> Result<Vec<u8>, String> {
    let mut pauses = patience.pauses.iter();
    loop {
        // Each try opens a new connection: the old one may be the one that hangs.
        match fetch_once(url, max, TIMEOUT, patience).await {
            Ok(bytes) => return Ok(bytes),
            Err(Failure::Final(e)) => return Err(e),
            Err(Failure::Passing(e)) => match pauses.next() {
                Some(pause) => tokio::time::sleep(*pause).await,
                None => return Err(e.into()),
            },
        }
    }
}

async fn fetch_once(url: &str, max: usize, timeout: Duration, patience: &Patience) -> Result<Vec<u8>, Failure> {
    let request = client(timeout, patience).map_err(Failure::Final)?.get(url);
    let mut res = nekko_net::send(CONNECTION, request)
        .await
        .map_err(|e| if e.is_blocked() { Failure::Final(e.to_string()) } else { Failure::Passing(OFFLINE) })?;
    let status = res.status();
    if status.is_server_error() || matches!(status.as_u16(), 408 | 429) {
        return Err(Failure::Passing(GITHUB_DOWN));
    }
    if !status.is_success() {
        return Err(Failure::Final(format!("{url} answered {status}")));
    }
    let too_large = || Failure::Final(format!("{url} is larger than expected"));
    if res.content_length().is_some_and(|n| n as usize > max) {
        return Err(too_large());
    }
    let mut out = Vec::new();
    while let Some(chunk) = res.chunk().await.map_err(|_| Failure::Passing(OFFLINE))? {
        out.extend_from_slice(&chunk);
        if out.len() > max {
            return Err(too_large());
        }
    }
    Ok(out)
}

/// How often each plugin was installed, by id.
type Counts = BTreeMap<String, u64>;

/// The counts Nekko Cloud keeps. `None` when it can't be asked: the page does without them.
async fn fetch_counts() -> Option<Counts> {
    let url = format!("{}/v1/plugins/counts", conf().counts.as_ref()?.trim_end_matches('/'));
    serde_json::from_slice(&fetch_once(&url, MAX_COUNTS_BYTES, COUNTS_TIMEOUT, &PATIENCE).await.ok()?).ok()
}

/// Counts one install, in the background: it never slows or fails the install. Sent only while the person helps
/// improve Nekko Agent. The random id is made for this install and kept nowhere; it stops the second try counting twice.
fn count_install(plugin: &str) {
    let Some(base) = conf().counts.as_ref().filter(|_| crate::telemetry::enabled()) else { return };
    let url = format!("{}/v1/plugins/installs", base.trim_end_matches('/'));
    let body = json!({ "id": plugin, "receipt": nekko_js::uuid() });
    tokio::spawn(async move {
        for wait in [Duration::ZERO, Duration::from_secs(60)] {
            tokio::time::sleep(wait).await;
            let Ok(client) = client(TIMEOUT, &PATIENCE) else { return };
            match nekko_net::send(CONNECTION, client.post(&url).json(&body)).await {
                Ok(res) if !res.status().is_server_error() => return,
                Err(e) if e.is_blocked() => return,
                _ => {}
            }
        }
    });
}

/// The kept catalog text and when it was fetched.
fn read_cache(dir: &Path, file: &str) -> Option<(String, i64)> {
    let v: Value = serde_json::from_str(&std::fs::read_to_string(plugins_dir(dir).join(file)).ok()?).ok()?;
    Some((v["text"].as_str()?.to_string(), v["fetchedAt"].as_i64()?))
}

/// The counts kept with the catalog, for offline use.
fn kept_counts(dir: &Path) -> Counts {
    let text = std::fs::read_to_string(plugins_dir(dir).join(CACHE_FILE)).unwrap_or_default();
    let kept = serde_json::from_str::<Value>(&text).unwrap_or(Value::Null);
    serde_json::from_value(kept["installs"].clone()).unwrap_or_default()
}

fn write_cache(dir: &Path, file: &str, text: &str, at: i64, installs: &Counts) -> Result<(), String> {
    let folder = plugins_dir(dir);
    std::fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
    let tmp = folder.join(format!("{file}.tmp-{}", std::process::id()));
    std::fs::write(&tmp, json!({ "fetchedAt": at, "text": text, "installs": installs }).to_string())
        .map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, folder.join(file)).map_err(|e| e.to_string())
}

fn plugins_dir(dir: &Path) -> PathBuf {
    dir.join("plugins")
}

/// The catalog: the kept copy while fresh, else fetched. Offline, the kept copy and why it is old.
async fn load(dir: &Path, refresh: bool) -> Result<(Catalog, i64, Option<String>), String> {
    let kept = read_cache(dir, CACHE_FILE);
    let fresh = kept.as_ref().is_some_and(|(_, at)| now_ms() - at < REFRESH.as_millis() as i64);
    let mut error = None;
    if refresh || !fresh {
        let index = index_url();
        let (index, counts) = tokio::join!(fetch(&index, catalog::MAX_CATALOG_BYTES), fetch_counts());
        match index.and_then(|b| {
            let text = String::from_utf8(b).map_err(|_| "the catalog is not UTF-8 text".to_string())?;
            let parsed = catalog::parse_catalog(&text, true)?;
            Ok((text, parsed))
        }) {
            Ok((text, parsed)) => {
                let at = now_ms();
                let _ = write_cache(dir, CACHE_FILE, &text, at, &counts.unwrap_or_else(|| kept_counts(dir)));
                return Ok((parsed, at, None));
            }
            Err(e) => error = Some(e),
        }
    }
    let Some((text, at)) = kept else {
        return Err(error.unwrap_or_else(|| "the plugin catalog could not be read".into()));
    };
    Ok((catalog::parse_catalog(&text, true)?, at, error))
}

/// The community catalog (#4704), kept and refreshed like Nekko's own. `None` while there is none, or when it can't be
/// read and no copy is kept: Nekko's own catalog shows without it.
async fn load_community(dir: &Path, refresh: bool) -> Option<Catalog> {
    let url = format!("{}/{}/index.json", conf().raw, conf().community.as_ref()?);
    let kept = read_cache(dir, COMMUNITY_CACHE_FILE);
    let fresh = kept.as_ref().is_some_and(|(_, at)| now_ms() - at < REFRESH.as_millis() as i64);
    if refresh || !fresh {
        let text = fetch(&url, catalog::MAX_CATALOG_BYTES).await.ok().and_then(|b| String::from_utf8(b).ok());
        if let Some((text, parsed)) = text.and_then(|t| catalog::parse_catalog(&t, false).ok().map(|c| (t, c))) {
            let _ = write_cache(dir, COMMUNITY_CACHE_FILE, &text, now_ms(), &Counts::new());
            return Some(parsed);
        }
    }
    catalog::parse_catalog(&kept?.0, false).ok()
}

/// The entry for `id`, and whether it is in Nekko's own catalog, which goes first.
async fn find(dir: &Path, id: &str) -> Result<(CatalogEntry, bool), String> {
    let (own, _, _) = load(dir, false).await?;
    if let Some(e) = own.entry(id) {
        return Ok((e.clone(), true));
    }
    let community = load_community(dir, false).await;
    let entry = community.as_ref().and_then(|c| c.entry(id)).cloned();
    entry.map(|e| (e, false)).ok_or_else(|| format!("{id} is not in Nekko's plugin catalog"))
}

/// The catalog as clients see it: each plugin with what this computer has and can install.
fn listing(
    mut catalog: Catalog,
    community: Option<Catalog>,
    store: &Store,
    installs: &Counts,
) -> Result<Value, String> {
    let own = catalog.plugins.len();
    let others = community.into_iter().flat_map(|c| c.plugins).filter(|e| catalog.entry(&e.id).is_none());
    let others: Vec<CatalogEntry> = others.collect();
    catalog.plugins.extend(others);
    let catalog = &catalog;
    let installed = store.list()?;
    let mut v = serde_json::to_value(catalog).map_err(|e| e.to_string())?;
    let kill = store.kill_list();
    for (i, (entry, out)) in catalog.plugins.iter().zip(v["plugins"].as_array_mut().into_iter().flatten()).enumerate() {
        if i >= own {
            out["community"] = json!(true);
        }
        if let Some(r) = entry.release_for(&conf().app_version) {
            out["available"] = json!({ "version": r.version, "level": r.level, "commit": r.commit });
        }
        if let Some(p) = installed.iter().find(|p| p.id == entry.id) {
            out["installed"] = json!(p.version);
        }
        if let Some(n) = installs.get(&entry.id) {
            out["installs"] = json!(n);
        }
        if let Some(b) = kill.as_ref().and_then(|k| k.blocked(&entry.id)) {
            out["blocked"] = serde_json::to_value(b).unwrap_or(Value::Null);
        }
    }
    Ok(v)
}

/// The listed release of `id` this Nekko Agent installs, fetched and checked.
async fn fetch_release(dir: &Path, id: &str) -> Result<(Package, Value), String> {
    let (entry, official) = find(dir, id).await?;
    let entry = &entry;
    let release = entry.release_for(&conf().app_version).ok_or_else(|| {
        let min = entry.releases.last().and_then(|r| r.minimum_nekko.clone()).unwrap_or_default();
        format!("{id} needs a newer Nekko Agent ({min} or later)")
    })?;
    if let Some(b) = Store::new(dir).blocked(id) {
        return Err(format!("{id} is on Nekko's plugin safety list: {}", b.reason));
    }
    let reads: Vec<_> = release.files.iter().map(|f| release_file(dir, entry, release, f)).collect();
    let bytes: Vec<Vec<u8>> = stream::iter(reads).buffered(FILES_AT_ONCE).try_collect().await?;
    let files: BTreeMap<String, Vec<u8>> = release.files.iter().map(|f| f.path.clone()).zip(bytes).collect();
    let pkg = catalog::verify_release(entry, release, files, official, &[]).map_err(|e| e.join("\n"))?;
    let mut about = json!({ "version": release.version, "commit": release.commit });
    if !official {
        about["community"] = json!({ "author": entry.author, "repo": entry.source.repo });
    }
    Ok((pkg, about))
}

/// Where a downloaded file is kept. The name is the listed digest (64 hex digits from the catalog reader), so it
/// can't leave the folder.
fn kept_file(dir: &Path, file: &ReleaseFile) -> PathBuf {
    plugins_dir(dir).join("catalog-images").join(&file.sha256)
}

/// One file of a release: the kept copy when its bytes are still the listed ones, else fetched at the pinned commit
/// and checked. Opening a plugin's page, inspecting it and installing it read the same files, and an install that
/// failed half way goes on from the files it has.
async fn release_file(
    dir: &Path,
    entry: &CatalogEntry,
    release: &Release,
    file: &ReleaseFile,
) -> Result<Vec<u8>, String> {
    use sha2::{Digest, Sha256};
    let listed = |b: &[u8]| {
        b.len() as u64 == file.size
            && Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect::<String>() == file.sha256
    };
    let kept = kept_file(dir, file);
    if let Some(b) = std::fs::read(&kept).ok().filter(|b| listed(b)) {
        return Ok(b);
    }
    let bytes = fetch(&catalog::file_url_at(&conf().raw, entry, release, &file.path), file.size as usize).await?;
    if !listed(&bytes) {
        return Err(format!("{} is not the file the catalog lists", file.path));
    }
    if let Some(folder) = kept.parent() {
        let _ = std::fs::create_dir_all(folder);
        let _ = std::fs::write(&kept, &bytes);
    }
    Ok(bytes)
}

/// Once installed, a plugin has its own copy: only its pictures stay kept, for the page.
async fn drop_kept_files(dir: &Path, id: &str) {
    let Ok((entry, _)) = find(dir, id).await else { return };
    let Some(release) = entry.release_for(&conf().app_version) else { return };
    for f in release.files.iter().filter(|f| entry.image(&f.path).is_none()) {
        let _ = std::fs::remove_file(kept_file(dir, f));
    }
}

/// One listed picture of `id` as a data URL.
async fn catalog_image(dir: &Path, id: &str, path: &str) -> Result<Value, String> {
    use base64::Engine as _;
    let (entry, _) = find(dir, id).await?;
    let entry = &entry;
    let file = entry.image(path).ok_or_else(|| format!("{path} is not a picture {id} lists"))?;
    let mime = catalog::image_mime(path).ok_or("not a png, jpeg or webp")?;
    let bytes = release_file(dir, entry, &entry.releases[0], file).await?;
    let data = base64::engine::general_purpose::STANDARD.encode(&bytes);
    Ok(json!({ "mime": mime, "dataUrl": format!("data:{mime};base64,{data}") }))
}

pub async fn route(ctx: &Ctx, channel: &str, args: &[Value]) -> Result<Value, String> {
    let dir = data_dir(ctx);
    match channel {
        "plugins:catalog" => {
            let refresh = args.first().and_then(Value::as_bool).unwrap_or(false);
            let (catalog, at, error) = load(&dir, refresh).await?;
            let community = load_community(&dir, refresh).await;
            let installs = kept_counts(&dir);
            let catalog = blocking(dir, move |store| listing(catalog, community, store, &installs)).await?;
            let mut out = json!({ "catalog": catalog, "fetchedAt": at });
            if let Some(e) = error {
                out["error"] = json!(e);
            }
            Ok(out)
        }
        "plugins:catalogImage" => {
            let path = args.get(1).and_then(Value::as_str).ok_or("name the picture")?;
            catalog_image(&dir, &id(args)?, path).await
        }
        "plugins:catalogInspect" => {
            let id = id(args)?;
            let (pkg, release) = fetch_release(&dir, &id).await?;
            let mut out = blocking(dir, move |store| to_value(store.inspect(&pkg)?)).await?;
            out["release"] = release;
            Ok(out)
        }
        "plugins:catalogInstall" => {
            let id = id(args)?;
            let approve = args.get(1).and_then(Value::as_str).map(str::to_string);
            let (pkg, release) = fetch_release(&dir, &id).await?;
            let mut out =
                blocking(dir.clone(), move |store| to_value(store.install(&pkg, approve.as_deref())?)).await?;
            if out["status"] != "needsApproval" {
                drop_kept_files(&dir, &id).await;
            }
            if let Some(i) = out.get_mut("inspection") {
                i["release"] = release;
            }
            // An update isn't another install.
            if out["status"] == "installed" {
                count_install(&id);
            }
            Ok(out)
        }
        "plugins:refreshKillList" => refresh_kill_list(ctx).await,
        _ => Err(format!("unknown channel {channel}")),
    }
}

fn id(args: &[Value]) -> Result<String, String> {
    args.first().and_then(Value::as_str).map(str::to_string).ok_or_else(|| "give the plugin's id".into())
}

fn to_value<T: serde::Serialize>(v: T) -> Result<Value, String> {
    serde_json::to_value(v).map_err(|e| e.to_string())
}

/// Runs `f` on the store, one store change at a time like every `plugins:*` call.
async fn blocking<T: Send + 'static>(
    dir: PathBuf,
    f: impl FnOnce(&Store) -> Result<T, String> + Send + 'static,
) -> Result<T, String> {
    tokio::task::spawn_blocking(move || {
        let _guard = crate::plugins::LOCK.lock().unwrap_or_else(|e| e.into_inner());
        f(&Store::new(&dir))
    })
    .await
    .map_err(|e| e.to_string())?
}

/// Fetches the safety list and keeps it; stops every installed plugin it newly names.
pub async fn refresh_kill_list(ctx: &Ctx) -> Result<Value, String> {
    let bytes = fetch(&kill_list_url(), MAX_KILL_LIST_BYTES).await?;
    let text = String::from_utf8(bytes).map_err(|_| "the plugin safety list is not UTF-8 text".to_string())?;
    let dir = data_dir(ctx);
    let (list, changed) = blocking(dir, move |store| {
        let before = store.kill_list();
        let list = store.keep_kill_list(&text, now_ms())?;
        let was = |id: &str| before.as_ref().is_some_and(|k| k.blocked(id).is_some());
        let changed: Vec<String> =
            store.list()?.into_iter().map(|p| p.id).filter(|id| was(id) != list.blocked(id).is_some()).collect();
        Ok((list, changed))
    })
    .await?;
    for id in &changed {
        if list.blocked(id).is_some() {
            crate::plugin_tools::stop(id);
        }
        crate::routes::active_mcp(ctx).stop_plugin(id);
        ctx.hub.publish(crate::plugins::CHANGED, json!({ "id": id }), false);
    }
    Ok(json!({ "generatedAt": list.generated_at, "blocked": list.plugins.len() }))
}

/// Fetches the safety list in the background, once.
pub fn refresh_soon(ctx: Ctx) {
    tokio::spawn(async move {
        let _ = refresh_kill_list(&ctx).await;
    });
}

/// Fetches the safety list at start and every 6 hours.
pub fn start(ctx: Ctx) {
    tokio::spawn(async move {
        loop {
            let wait = match refresh_kill_list(&ctx).await {
                Ok(_) => REFRESH,
                // Offline or unreachable: the kept list stays in force.
                Err(_) => RETRY,
            };
            tokio::time::sleep(wait).await;
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;
    use std::sync::atomic::{AtomicUsize, Ordering};
    use tokio::io::{AsyncReadExt, AsyncWriteExt};

    const QUICK: Patience = Patience {
        connect: Duration::from_millis(500),
        stall: Duration::from_millis(150),
        pauses: &[Duration::from_millis(5), Duration::from_millis(5)],
    };

    /// Answers the connections in turn with `answers`, the last one from then on. An empty answer hangs.
    async fn server(answers: &'static [&'static str]) -> (String, Arc<AtomicUsize>) {
        let l = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = format!("http://127.0.0.1:{}/f", l.local_addr().unwrap().port());
        let seen = Arc::new(AtomicUsize::new(0));
        let count = seen.clone();
        tokio::spawn(async move {
            loop {
                let (mut socket, _) = l.accept().await.unwrap();
                let answer = answers[count.fetch_add(1, Ordering::SeqCst).min(answers.len() - 1)];
                tokio::spawn(async move {
                    let _ = socket.read(&mut [0u8; 2048]).await;
                    let _ = socket.write_all(answer.as_bytes()).await;
                    if answer.is_empty() || answer.contains("Length: 9") {
                        tokio::time::sleep(Duration::from_secs(5)).await;
                    }
                });
            }
        });
        (url, seen)
    }

    const OK: &str = "HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nhi";
    const HALF: &str = "HTTP/1.1 200 OK\r\nContent-Length: 9\r\nConnection: close\r\n\r\nhi";
    const BUSY: &str = "HTTP/1.1 503 Busy\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
    const GONE: &str = "HTTP/1.1 404 Gone\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";

    #[tokio::test]
    async fn a_download_that_hangs_or_fails_for_a_moment_is_tried_again() {
        for first in [&["", OK], &[HALF, OK], &[BUSY, OK]] {
            let (url, seen) = server(first).await;
            assert_eq!(fetch_patiently(&url, 10, &QUICK).await.unwrap(), b"hi");
            assert_eq!(seen.load(Ordering::SeqCst), 2);
        }
    }

    #[tokio::test]
    async fn a_download_that_keeps_failing_says_why_in_plain_words() {
        for (answers, says, tries) in [(&[""], OFFLINE, 3), (&[BUSY], GITHUB_DOWN, 3)] {
            let (url, seen) = server(answers).await;
            assert_eq!(fetch_patiently(&url, 10, &QUICK).await.unwrap_err(), says);
            assert_eq!(seen.load(Ordering::SeqCst), tries);
        }
        // A file that isn't there won't be there a second later.
        let (url, seen) = server(&[GONE]).await;
        assert!(fetch_patiently(&url, 10, &QUICK).await.unwrap_err().contains("404"));
        assert_eq!(seen.load(Ordering::SeqCst), 1);
    }
}
