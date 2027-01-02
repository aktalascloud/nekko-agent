//! Local Windows F1 voice for Narrate and Voice over. No microphone, network or shell.
use super::{Pcm, Reading, chunks, join_pieces, read_wav};
use base64::Engine;
use serde_json::{Value, json};
use std::path::PathBuf;
use std::process::Stdio;
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};

pub const ID: &str = "tiny-vanya:f1";

pub fn available() -> bool {
    let root = std::env::var_os("NEKKO_MODELS")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("C:/AI/MODELS"))
        .join("audio/tts/tiny-vanya");
    ["f1.onnx", "f1.json", "packages/tiny_vanya/onnx_infer.py", "packages/espeakng_loader/__init__.py"]
        .iter()
        .all(|file| root.join(file).is_file())
        && runtime().is_some()
}

fn runtime() -> Option<(PathBuf, PathBuf)> {
    let exe = std::env::current_exe().ok()?;
    let bin = exe.parent()?;
    let python = bin.join("atomic/python/python.exe");
    let script = bin.join("diffusion/speech.py");
    (python.is_file() && script.is_file()).then_some((python, script))
}

pub fn resolve(params: &Value, lang: Option<&str>) -> Option<Value> {
    let requested = params.get("voiceId").and_then(Value::as_str).unwrap_or("");
    if !matches!(lang, None | Some("ru" | "en"))
        || (!requested.is_empty() && requested != ID && !requested.starts_with("kokoro:"))
        || !available()
    {
        return None;
    }
    let mut result = params.as_object()?.clone();
    result.insert("voiceId".into(), json!(ID));
    let speed = params.get("speed").and_then(Value::as_f64).unwrap_or(1.2);
    result.insert("speed".into(), json!(speed.clamp(0.75, 1.35)));
    Some(Value::Object(result))
}

pub async fn take(reading: &Reading, text: &str) -> Result<Pcm, String> {
    let (python, script) = runtime().ok_or("Не найден модуль озвучки Tiny Vanya.")?;
    let mut child = tokio::process::Command::new(python)
        .args(["-I", "-B", "-X", "utf8", "-u"])
        .arg(script)
        .creation_flags(0x0800_0000)
        .kill_on_drop(true)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| "Не удалось запустить Tiny Vanya.")?;
    let mut input = child.stdin.take().ok_or("Нет входного потока Tiny Vanya.")?;
    let mut output = BufReader::new(child.stdout.take().ok_or("Нет выходного потока Tiny Vanya.")?).lines();
    let mut pieces = Vec::new();
    for piece in chunks(text, 600) {
        let job = json!({"text": piece, "speed": reading.speed, "pitch_range": reading.intonation});
        let line = tokio::time::timeout(std::time::Duration::from_secs(90), async {
            input.write_all(format!("{job}\n").as_bytes()).await?;
            output.next_line().await
        })
        .await
        .map_err(|_| "Tiny Vanya не ответила вовремя.")?
        .map_err(|_| "Не удалось прочитать ответ Tiny Vanya.")?
        .ok_or("Проверьте файлы Tiny Vanya F1.")?;
        let reply: Value = serde_json::from_str(&line).map_err(|_| "Некорректный ответ Tiny Vanya.")?;
        let wav = reply["wav"].as_str().filter(|v| v.len() <= 24_000_000).ok_or("Не удалось озвучить текст.")?;
        let bytes = base64::engine::general_purpose::STANDARD.decode(wav).map_err(|_| "Ошибка декодирования WAV.")?;
        pieces.push(read_wav(&bytes)?);
    }
    join_pieces(&pieces)
}
