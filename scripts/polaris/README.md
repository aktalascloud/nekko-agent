# Локальная сборка Polaris

## Профиль NeoHorse для RX 580 2048SP

В каталоге `text/NeoHorse-Polaris` под `NEKKO_MODELS` нужны два файла.

- `NeoHorse_1-9B-GSQ-RCO-IQ4_XS.gguf` — [веса автора](https://huggingface.co/abenzerps/NeoHorse-1-9B-Uncensored-GSQ-RCO-GGUF/blob/main/NeoHorse-1-9B-GSQ-RCO-IQ4_XS.gguf). Замените первый дефис на подчёркивание, иначе старый сканер пропускает файл как вспомогательный. SHA-256 `d465fb8b661122ed0309a27c467c6b866bfc9306737cef537e03a424e7eeeaff`. У этой копии смешанные веса, в заголовке GGUF указан IQ3_S.
- `Qwen3.5-9B.mmproj-Q8_0.gguf` — проектор изображений на CPU.

Выберите `local/NeoHorse-Polaris/NeoHorse_1-9B-GSQ-RCO-IQ4_XS` в Неко. В профиле модели задайте 131072 токена, один слот, 12 потоков, отключите рассуждения. Скрипт `apps/desktop/atomic/launch.py` фиксирует TurboQuant 4, Flash Attention, batch 1024, ubatch 512, сэмплинг на Vulkan и генерацию без MTP. Для запуска необходим проектор. Проверка аргументов — `python -B scripts/polaris/test_launch.py`.

### Локальные калиброванные варианты

Поместите проверенный GGUF в подкаталог `.companions` рядом с исходной моделью. После сверки SHA-256 с результатом сборки запишите в UTF-8 файл `.companions/NeoHorse-active.txt` одно имя из `NeoHorse-EO.gguf`, `NeoHorse-Fit.gguf`, `NeoHorse-Fast.gguf`, `NeoHorse-Hybrid.gguf` или `NeoHorse-Sprint.gguf`. Это локальные варианты. Веса в репозиторий не входят. При следующей загрузке лаунчер подставит выбранный путь в `-m`. ID чатов, оригинал и путь к проектору сохранятся. Удалите файл выбора или установите `NEKKO_NEO_ORIGINAL=1` до запуска для возврата к оригиналу. При некорректном выборе запуск прервётся.

### Перестановка весов Q4_K и Q6_K

Патч 04 адаптирует [однокарточный вариант Rosetta Valight](https://github.com/yuyoi/Rosetta-Valight/tree/4e7027c6e132bff56366bfb69823459eac976bf9/llama_patch) для Vulkan в b13721. Лицензия MIT находится рядом с патчем. Изменение касается копии весов в видеопамяти. GGUF остаётся исходным. Исходные настройки Valight используют 8 строк IQ3_XXS и 4 строки Q6_K. Профиль Wave64 ниже обрабатывает по 4 строки для обоих форматов. Перестановка IQ3 и режим INT8 отключены. Для переставленных весов требуется `GGML_VK_DISABLE_CODEGEN=1`, иначе сгенерированные операции могут прочитать данные в неверном порядке. Скрипт запуска выставляет его автоматически.

После сборки сервера с патчами из `patches/llama.cpp/series` соберите шейдеры из каталога проекта. Замените `$serverBin` на каталог с собранным `llama-server.exe`. Для повторного использования оставьте каталог `valight` рядом с входными DLL сборщика `stage.ps1`.

```powershell
git clone https://github.com/yuyoi/Rosetta-Valight.git .scratch/valight-src
git -C .scratch/valight-src checkout --detach 4e7027c6e132bff56366bfb69823459eac976bf9
./scripts/polaris/build-valight.ps1 -ValightSource "$PWD/.scratch/valight-src" -Output "$serverBin/valight"
```

В установленном приложении файлы SPIR-V и лицензия лежат в `runtime/resources/bin/atomic/valight`. Для контрольного прогона со стандартными матричными ядрами запустите Неко с `NEKKO_DISABLE_VALIGHT=1` и перезагрузите модель. Без комплекта шейдеров лаунчер запускает стандартный режим.

### Wave64 и контрольные точки

Патч 05 добавляет специализированное умножение IQ3_XXS в пути FP32. На RX 580 2048SP вариант 4 обрабатывает 128 строк весов и 64 токена за рабочую группу из четырёх волн. Быстрый путь включает только лаунчер NeoHorse. Длинный промпт делится перед последними 36 токенами, поэтому при изменении конца запроса сервер может восстановить ближнюю контрольную точку. Проверка общего префикса остаётся штатной. Короткие запросы и объём KV-кэша не меняются.

- Для сравнения с предыдущей версией задайте `NEKKO_DISABLE_WAVE64=1` до запуска приложения и заново загрузите модель.
- Для сравнения с прежним профилем без GDN и дополнительных оптимизаций внимания задайте `NEKKO_NEO_PROFILE=baseline` и перезагрузите модель. Старое значение `peak` использует проверенные настройки по умолчанию.
- Сохраните прежние файлы GGUF. Повторная квантизация и дополнительная копия матрицы в VRAM не нужны.

### Загрузка весов на Windows

Все локальные профили llama.cpp в Неко получают `--load-mode dio`. В сборке Windows на патче 09 это также значение по умолчанию у `llama-server` и при создании стандартных параметров модели. Загрузчик mtmd читает веса проектора через тот же выровненный файловый ввод. Метаданные GGUF остаются за стандартным парсером. При недоступности прямого ввода сохраняется штатный резервный путь. Проверьте `opened with unbuffered I/O` для обоих файлов, а также `mtmd_backends: using CPU backend`. Явный `--load-mode` управляет основной моделью. Чтобы отключить DIO и у неё, и у проектора, задайте `NEKKO_DISABLE_DIRECT_IO=1` перед запуском программы.

Для `sd-cli` и `sd-server` патч [diffusion-dio.patch](diffusion-dio.patch) включает выровненное чтение обычных файлов тензоров в Windows. Маркер успешного чтения — `Direct I/O tensor read OK`. Архивы и явно заданный mmap обрабатываются штатно. При ошибке чтения весь тензор перечитывается обычным потоком. Действует тот же переключатель отключения. Эта настройка касается загрузки весов, она не меняет формат GGUF или тип KV-кэша.

### Выбор токена

У исходной NeoHorse включён `--backend-sampling`. Исключение — проверенный локальный вариант `NeoHorse-Fast.gguf`. Для него используются 4 потока Xeon, выбор токена с `NEKKO_SPARSE_PENALTIES=1` на CPU, четыре волны для Q4_K и восемь для Q6_K. Размер пакета команд Vulkan ограничен 1024 узлами. `GGML_VK_SINGLE_SYNC` снимается. Для сравнения с настройками исходной модели без замены GGUF задайте `NEKKO_DISABLE_FAST_TUNING=1` до запуска и перезагрузите модель. Для проверки сэмплинга на Xeon задайте `NEKKO_DISABLE_BACKEND_SAMPLING=1`. Патч 10 использует [изменение llama.cpp для top-k](https://github.com/ggml-org/llama.cpp/pull/32458) и добавляет отдельный режим `NEKKO_SPARSE_PENALTIES=1`. Если перед top-k применяются только штрафы, не увеличивающие логиты, сохраняются кандидаты с запасом на размер окна повторов. В окне длины N штраф может затронуть максимум N различных токенов. Из k + N предыдущих кандидатов как минимум k сохранят оценку. При k + N > 128, поощрениях и неподходящем порядке обработки используется полная выборка. Короткая проверка на Windows после применения патчей — `python -B scripts/polaris/test-direct.py <llama.cpp> <stable-diffusion.cpp>`. Нужен g++ с поддержкой AVX2.

Для NeoHorse зафиксирован микробатч 512. Он сокращает резерв вычислительного буфера Vulkan с 400 до 200 МиБ и сохраняет 131072 позиции.

### GDN и TurboQuant4

Примените все строки [серии llama.cpp](../../patches/llama.cpp/series) по порядку на `9835ebd03`. Запустите `build-valight.ps1` из инструкции выше. Нужны 11 файлов SPIR-V и лицензия. Обновляйте их вместе с DLL и `launch.py`. Скрипт правит временную копию исходника GDN и сохраняет оригинал Rosetta.

- При декодировании GDN объединяет девять подготовительных операций. Патч [gdn-precision.patch](gdn-precision.patch) воспроизводит `log1p`, суммирует квадраты по двум волнам по 64 значения и масштабирует после нормализации. На столбец состояния приходится 8 потоков. `NEKKO_DISABLE_GDN=1` отключает объединение.
- Патч 08 сохраняет порядок узлов подготовки GDN при переходе между префиллом, картинками и генерацией. Ограничение в один токен проверяется при запуске объединённого ядра. Без этого исправления первая картинка могла распознаться верно, а следующие давали пустые ответы или посторонний текст. Для регрессии отправляйте несколько разных картинок через один процесс сервера, вставив между сериями текстовый запрос.
- Для исходного GGUF у Q4_K и Q6_K оставлены 8 волн и порог GEMM 48. Профиль Fast меняет число волн только у Q4_K. С порогом 16 результат проверки падал с 86 до 85 на 174 запусках, включая прогоны без GDN. Четыре волны меняли ещё ряд ответов. В IQ3_S четыре строки делят загруженную часть входного вектора. Группы по 32 потока применяют четыре знака перед преобразованием в FP32. Для сравнения задайте `NEKKO_DISABLE_IQ3S=1`.
- Патчи 06 и 07 используют плотное размещение K/V для одного слота. При префилле от 128 запросов на блок и не менее 512 позиций новое ядро распаковывает Turbo4 в FP32 один раз на слой и блок. Временная память переиспользуется, до 1 ГиБ на 131072 позициях. Если при расширении расчётный запас меньше 256 МиБ, движок читает сжатые K/V напрямую. `NEKKO_T4_LOW_VRAM=1` всегда выбирает этот путь. Постоянный кэш K и V занимает 1056 МиБ.
- На одном входном токене от 2048 позиций включается специализированное ядро GQA. Оно делит работу по ключам, использует одну пару K/V для четырёх голов запроса и штатную редукцию split-K. Идея взята из [реализации для GCN](https://github.com/RushDelta/llama.cpp-mi25/commit/5bf82b3006bff335369088f6dceec5513e3cd12c). Здесь добавлены распаковка Turbo4 и параллельные суммы по 32 потока. При неподходящих размерах, масках или отсутствии SPIR-V используется штатный путь.
- `NEKKO_DISABLE_T4_PREFILL=1` и `NEKKO_DISABLE_T4_DECODE=1` раздельно отключают эти оптимизации. `NEKKO_TRACE_KV=1` печатает первые формы тензоров и выбор ядер в stderr. На длинном запросе проверьте строки `rows=0 expand=1` и `decoder=1`. Сравнивайте одинаковые запросы при пустом кэше и одинаковом количестве выходных токенов.


### Stable Diffusion и MOSS

В `scripts/polaris/ggml.patch` добавлен отдельный путь Q8_0 для проприетарного драйвера AMD, Wave64 и PCI ID 67df/6fdf. Плитка 64×128×32 с четырьмя волнами повторно использует веса для 128 токенов. Движок проверяет доступную память группы перед выбором ядра. Для контрольного прогона задайте `GGML_VK_DISABLE_POLARIS_Q8=1`. Сохраняйте автоматический выбор внимания и свёрток. Эксперимент с геометрией Flash Attention D=128 из Rosetta дал белое изображение на этом драйвере, поэтому его исключили из сборки.


## Сборка

База оболочки — feravolt/nekko-agent cae20dd23. Проверки движков проводились на переносимом пакете 0.12.1029.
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
   `scripts/polaris/server.patch` к этому дереву для сборки HTTP-сервера MinGW. Скрипт diffusion.ps1 применит diffusion-dio.patch, для ручной сборки примените его отдельно. Включите сабмодуль ggml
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

   Для проверки установите `NEKKO_LLAMA_SOURCE` в абсолютный путь к репозиторию llama.cpp с базовым коммитом. Из корня Неко выполните `python -B patches/export.py --check`. Ожидаемое дерево после 10 патчей — `8860b53427aa7b7ef5c8e5353a866f93879daa73`.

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
