# Локальная сборка Polaris

База — feravolt/nekko-agent 84fe9d46c, переносимый пакет 0.12.1022.
Проверено на Windows x64. Для сборки нужны PowerShell 7, Python 3.11+, Node 24 с npm,
Rust 1.96.0 MSVC, библиотеки MSVC 14.44, Windows SDK, CMake, Ninja, MinGW-w64, Vulkan headers и glslc, 7-Zip.
Сценарии по умолчанию используют переносимые инструменты из C:/AI/KoboldCpp/build.
Пути меняются параметрами Tools, Vk, SevenZip и Polaris. Сборка не ставит драйверы.

1. Создайте `.scratch`. Скачайте [базовый пакет](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/NekkoAgent-0.12.1022-x64.exe)
   в эту папку, сохранив имя. Выполните `pwsh -File scripts/polaris/base.ps1`.
   Скрипт проверяет SHA-256 и распаковывает Electron, Python, библиотеки и медиаутилиты.
   Не запускайте приложение до завершения всех шагов.
2. В корне выполните `npm ci --ignore-scripts --no-audit --no-fund`, `npm run build:core`,
   `npm run build --workspace=apps/cli`, `npm run typecheck -w @nekko-agent/desktop`,
   `npm run build -w @nekko-agent/desktop`. При обновлении облачного списка запустите
   `python -X utf8 -B scripts/refresh-kilo.py` перед сборкой. Команда делает сетевые пробы.
3. Подготовьте `vendor/stable-diffusion.cpp` из leejet/stable-diffusion.cpp по ревизии
   `patches/stable-diffusion.cpp/base-commit` с core.autocrlf=false. Примените патчи из
   `series` в заданном порядке через git am --keep-cr. Дерево должно иметь хеш
   `b0a660b33c3623358b8e3fa8bc3757ff38f7e33b`. Примените через git apply патч
   `scripts/polaris/server.patch` к этому дереву для сборки HTTP-сервера MinGW. Включите сабмодуль ggml
   (`git submodule update --init --depth 1 ggml` в каталоге движка). В каталоге ggml
   выполните git apply с абсолютным путём к `scripts/polaris/ggml.patch`.
   Патч из сборки Atomic Chat Polaris ограничивает специальные настройки очереди
   картами GCN Wave64 с идентификаторами 67df и 6fdf.
4. Из корня выполните по очереди `pwsh -File scripts/polaris/daemon.ps1`,
   `pwsh -File scripts/polaris/diffusion.ps1`, `pwsh -File scripts/polaris/whisper.ps1`.
   Если в переносимом комплекте MSVC 14.29, задайте `-CrtLib` для daemon.ps1 с путём
   к `VC/Tools/MSVC/14.44.35207/lib/onecore/x64` из Microsoft.VC.14.44.17.14.CRT.x64.OneCore.Desktop.base.
   Этот каталог нужен для статической линковки ONNX Runtime. В проверенной локальной сборке
   объект Rust после полной LTO был повторно слинкован с этими библиотеками.
   Сервер Rust собирается в Release с полной LTO, Whisper работает на CPU AVX2.
5. Подготовьте каталог bin с llama-server.exe и DLL из [Polaris b13596](https://github.com/aktalascloud/llama.cpp-polaris-rx580-vulkan-avx2).
   Штатный путь — соседний проект Polaris-llama-atomic/runtime/bin.
   Выполните `pwsh -File scripts/polaris/stage.ps1 -Prepare` (можно передать `-Polaris путь`),
   затем `pwsh -File scripts/polaris/stage.ps1`. Первый вызов заменяет исходные GPU-библиотеки,
   перепаковывает app.asar с новым интерфейсом и переключает канал GitHub. Второй ставит
   nekkod и графический движок. Для переноса нужны Start-Polaris.cmd, runtime и отдельно веса.
   Не включайте profile в дистрибутив.

## Проверка

Из корня в PowerShell при свободной видеопамяти

```powershell
python -B scripts/polaris/test_launch.py
python -B scripts/test-kilo.py
node --test apps/desktop/scripts/russian-copy.node-test.mjs
$bin = 'runtime/resources/bin'
& "$bin/atomic/python/python.exe" -I -B -X utf8 scripts/test-moss.py
& "$bin/atomic/python/python.exe" -I -B -X utf8 scripts/test-studio.py
$model = 'C:/AI/MODELS/text/NeoHorse-1-9B-GSQ-RCO-IQ4_XS.gguf'
python -X utf8 -B scripts/test-atomic.py $model --context 131072
python -X utf8 -B scripts/test-atomic.py $model --draft mtp --context 65536
python -X utf8 -B scripts/test-aio-cpu.py "$bin/nekkod.exe" --neohorse
cargo test --locked -p nekko-engine --test image_families -p nekko-remote --test phone_image
python -B patches/export.py --check
```

Серия Atomic Engine в patches/atomic-engine сохранена для сравнения с исходным портом.
В engine/src/poly/engine.cpp для ревизии 7927c244c проверка loop_adapter принимает только
qwen4exp. В engine/CMakeLists.txt нет Vulkan-бэкенда Strata. Параметры HIP из старого
профиля не передаются в llama.cpp. Папка atomic оставлена для совместимости путей Python.

## Выпуск для Windows

После подготовки runtime создайте пустую папку outputs для сборки или укажите новую версию в VERSION.txt перед сборкой. В PowerShell 7 с NSIS и 7-Zip в PATH выполните из корня проекта

```powershell
$v = (Get-Content VERSION.txt -Raw).Trim()
makensis "/DVERSION=$v" scripts/polaris/installer.nsi
7z a -tzip -mx=5 "outputs/Nekko-Polaris-$v-win-x64.zip" runtime Start-Polaris.cmd Install-Polaris.cmd Install-Polaris.ps1 README.md LICENSE VERSION.txt docs/aio-gpt.md docs/aio-gpt.sha256 scripts/check-aio.py
7z t "outputs/Nekko-Polaris-$v-win-x64.zip"
7z t "outputs/Nekko-Polaris-$v-Setup.exe"
pwsh -File scripts/polaris/feed.ps1
```

Загрузите EXE, ZIP, latest.yml и SHA256SUMS.txt в один релиз aktalascloud/nekko-agent.
Для проверки обновлений нужен опубликованный стабильный релиз с меткой Latest.
Сборка 0.12.1024 использует семь моделей в интерфейсе и рое. Самостоятельный nekkod
из этого пакета собран с прежним списком из пяти моделей. После изменения списка
пересобирайте и оболочку, и nekkod для синхронизации прямого API.
