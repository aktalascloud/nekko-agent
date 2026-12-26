# Локальная сборка Polaris

База — feravolt/nekko-agent cae20dd23, переносимый пакет 0.12.1022.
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
   `b6fed23919678eb2d0ac1ea6f374f7d2e6be6cff`. Примените через git apply патч
   `scripts/polaris/server.patch` к этому дереву для сборки HTTP-сервера MinGW. Включите сабмодуль ggml
   (`git submodule update --init --depth 1 ggml` в каталоге движка). В каталоге ggml
   выполните git apply с абсолютным путём к `scripts/polaris/ggml.patch`.
   Патч из сборки Atomic Chat Polaris ограничивает специальные настройки очереди
   картами GCN Wave64 с идентификаторами 67df и 6fdf.
4. Из корня выполните по очереди `pwsh -File scripts/polaris/daemon.ps1`,
   `pwsh -File scripts/polaris/diffusion.ps1`, `pwsh -File scripts/polaris/whisper.ps1`.
   Если в переносимом комплекте MSVC 14.29, задайте `-CrtLib` для daemon.ps1 с путём
   к `VC/Tools/MSVC/14.44.35207/lib/onecore/x64` из Microsoft.VC.14.44.17.14.CRT.x64.OneCore.Desktop.base.
   Этот каталог нужен для статической линковки ONNX Runtime.
5. Соберите b13721 из чистого ggml-org/llama.cpp по `patches/llama.cpp/base-commit`.
   Примените `git apply` с абсолютным путём к каждому файлу из `patches/llama.cpp/series` в порядке списка.
   Файл содержит изменения Polaris и поддержку T2 по [MiniCPM5 Looped](https://github.com/punal100/MiniCPM5-Looped-512K)
   для MCPMLOOP_V1, блока 12–18, двух проходов с независимым KV. Применяется только проверенный адаптер.
   Для w64devkit GCC 16.2, Vulkan SDK и Ninja из каталога исходников движка

   ```powershell
   $flags = '-O3 -DNDEBUG -march=haswell -mtune=haswell -mstackrealign -fno-lto'
   cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release `
     "-DCMAKE_C_FLAGS_RELEASE=$flags" "-DCMAKE_CXX_FLAGS_RELEASE=$flags" `
     -DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON `
     -DLLAMA_BUILD_NUMBER=13721 -DLLAMA_BUILD_COMMIT=9835ebd03-polaris `
     -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_OPENSSL=OFF `
     -DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=OFF -DGGML_VULKAN=ON -DGGML_OPENMP=ON
   ninja -C build -j 8 llama-server
   ```

   Вернитесь в корень Nekko. Передайте абсолютный путь к `build/bin` через `-Polaris`.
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
$mini = 'C:/AI/MODELS/text/MiniCPM5-15B-A2.5B-abliterated-FIT-IQ3_XXS.gguf'
python -X utf8 -B scripts/polaris/compare.py "$bin/atomic/bin/llama-server.exe" $mini --kv turbo4 --reason
python -X utf8 -B scripts/test-atomic.py $mini --context 131072 --kv turbo4
python -X utf8 -B scripts/polaris/compare.py "$bin/atomic/bin/llama-server.exe" $mini --kv turbo4 --ub 1024 --polaris-moe --moe4 --prefill --orders 128
# Для контроля используйте предыдущий сервер, --ub 512 и уберите --moe4.
# Для короткого запроса задайте --orders 32. Для проверки вывода уберите --prefill.
python -X utf8 -B scripts/test-aio-cpu.py "$bin/nekkod.exe" --minicpm5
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
При обновлении списка Kilo пересобирайте оболочку и nekkod вместе.
