# Локальная сборка Polaris

## Выпуск 0.12.1034

FeraVolt 071c26dc7 (#62) добавляет локальный журнал опыта. Для llama.cpp 7f5d6806d адаптированы патчи 1, 2 и 13 к изменению RMSNorm в ggml-org/llama.cpp #35720. Проверяйте полную серию из 20 патчей и хеши ответов. Сохранены DIO, Turbo4, Valight и проектор на CPU. TinyASR 82df8aaa2 собирается с двумя CPU-патчами, stable-diffusion.cpp 400a53052 с 13 патчами и дополнительными правками сервера, DIO и ggml.

DeskDive f50349147 (0.6.0-rc1) собирается отдельно от дистрибутива. Для стабильного Rust в одноразовой копии замените экспериментальный trim-paths в Cargo.toml на --remap-path-prefix=<путь к исходникам>=build в RUSTFLAGS. Сохраните -C target-cpu=haswell, opt-level=3, fat LTO и codegen-units=1. Команда сборки cargo build --locked --release --bin deskdive. MCP запускается по запросу с аргументом mcp.

## Выпуск 0.12.1033

Слияние FeraVolt до e41125530 (#61). В llama.cpp ffb7903aa константа 4 задаёт число столбцов в блоке. Настройки Polaris для IQ3_XXS и IQ3_S перенесены в 5 и 6 соответственно. Константа 5 зарезервирована для upstream IQ3_S. Профиль Wave64 выбирает число потоков в шейдере. Не меняйте порядок аргументов на стороне CPU отдельно от шейдера. Патч 20 возвращает обработку неполных строк для четырёх шейдеров IQ3_S, IQ3_XXS, IQ4_XS и Q6_K.

TinyASR c2e03f264 использует две правки CPU. Для stable-diffusion.cpp 400a53052 примените 13 патчей, затем сервер и DIO. DeskDive 68349a83f собирается отдельно с RUSTFLAGS=-Ctarget-cpu=haswell, opt-level=3, fat LTO и одним блоком генерации кода. В установщике его нет.

## Выпуск 0.12.1032

FeraVolt #54 (2f7edfce7), llama.cpp 46974534e, TinyASR c2e03f264 с повторным использованием фильтров Mel и памяти VAD, stable-diffusion.cpp 400a53052 с 12 патчами. Atomic остаётся архивом. Для проверки архива задайте NEKKO_ATOMIC_SOURCE. DeskDive собирается отдельно для локального MCP и в установщик не входит.

Патчи Vulkan 16–18 переносят [выбор строк Flash Attention](https://github.com/ggml-org/llama.cpp/pull/36233), [выделение временной памяти](https://github.com/ggml-org/llama.cpp/pull/36317) и [события устройства](https://github.com/ggml-org/llama.cpp/pull/36318). После обновления ggml проверяйте, что типы Turbo3 и Turbo4 разрешены в SET_ROWS (патч 19). Одной проверки применения серии недостаточно. Запускайте bench-neo.py с реальным GGUF.

## Выпуск 0.12.1031

Выполнено слияние истории FeraVolt до d7a563512, включая 11 патчей stable-diffusion.cpp и локальный TinyASR. Для следующих синхронизаций сохраняйте оба родителя слияния. Squash отбрасывает связь с upstream. Проверка после обновления — `git rev-list --left-right --count origin/main...upstream/main`, справа должен быть ноль на момент слияния.

Проверены на RX 580 2048SP и Xeon E5-2696 v3 запуск NeoHorse с E5 и Laya в отдельном профиле, RU/EN через локальные процессы Kokoro и TinyASR, генерация WAV в SA3 и ACE-Step, а также PNG 256 × 256 через MOSS (8 шагов, 40,20 с на граф). Физический микрофон, удалённые ответы Kilo и LAN и приложение телефона не проверены. Набор для распознавания загружается отдельно. Запустите `python -B scripts/install-tinyasr.py` из корня проекта.

## Проверка NeoHorse при 128К

Ветка Polaris использует [llama.cpp b13792](https://github.com/ggml-org/llama.cpp/releases/tag/b13792). Патч 13 сохраняет совмещённое сложение с остаточным сигналом в шейдере Valight для однотокенного Q4_K/Q6_K. Генератор эпилогов из [№35040](https://github.com/ggml-org/llama.cpp/pull/35040) не должен читать переставленные веса. Проверка формы, типа, шага и выравнивания выполняется до выбора шейдера. Изменения для нескольких столбцов Q8_0 на GCN и защиты от гонки при выборе размеров плиток теперь берутся из upstream.

Патч 14 сохраняет быстрый отбор top-k, когда тест запрещает токены конца ответа через `ignore_eos`. При `NEKKO_SPARSE_PENALTIES=1` к размеру выборки добавляются число запрещённых токенов и длина окна штрафов. После этого применяются штатные штрафы и сортировка. Если итог больше 128 или есть произвольные смещения логитов, используется обычный путь. В чате завершение ответа остаётся штатным.

Патч 15 добавляет для Precision на Polaris второй размер блока IQ3_XXS. При POL_TILE=6 движок может использовать блок 64×128 для длинных входов и 128×64 для коротких. NEKKO_ALIGN_TAIL=1 выравнивает границу перед последними контрольными точками по 128 токенам, если хвост остаётся в диапазоне 8–32. Все токены обрабатываются.

Для проверки соберите `scripts/polaris/test-sparse.cpp` тем же компилятором, что и сервер. Из корня пропатченного llama.cpp выполните команду, где `$repo` указывает на корень Неко

```powershell
g++ -std=c++17 -O2 -Iinclude -Icommon -Iggml/include "$repo/scripts/polaris/test-sparse.cpp" -o build/bin/check-sparse.exe build/bin/libllama-common.dll build/bin/libllama.dll
& ./build/bin/check-sparse.exe
```

Параметр `--chat` вместо `--full` запускает короткие задания из `compare.py`, три поиска по заказам и два ответа по 512 токенов с разными настройками завершения. Сравнивайте хеши ответов, число правильных решений и скорость отдельно.

Для отдельного замера выгрузите модель, оставьте GPU свободным и выполните из корня проекта

```powershell
python -B scripts/polaris/bench-neo.py runtime/resources/bin/atomic "$env:NEKKO_MODELS/text/NeoHorse_Precision.gguf" --full
```

Если переменная `NEKKO_MODELS` не задана, укажите полный путь к файлу. Прогрев занимает 128 входных и 16 выходных токенов. После двух прогонов 2048 + 128 флаг `--full` добавляет 130944 + 128. Вход состоит из повторённого русско-английского фрагмента. Скрипт отключает повторное использование промпта, передаёт токены напрямую и проверяет фактические счётчики сервера. Скорость префилла вычисляется по всему входу, скорость генерации по ответу. Проверка хеша служит для сравнения детерминированных ответов и не измеряет качество рассуждений.

Путь `atomic` сохранён для совместимости. Сервер для Vulkan в нём — llama.cpp. На ревизии [Atomic fe80adb](https://github.com/AtomicBot-ai/atomic-engine/tree/fe80adb0c645dff8d9ca3d66918e5f4872c0b1ea) скомпилированы CPU-компоненты на Haswell и прочитан каталог GGUF. Текстовый Vulkan-бэкенд для этой карты отсутствует, сравнения скорости с Atomic нет.

## Профиль NeoHorse для RX 580 2048SP

Скачайте два файла из [TalasCloud](https://huggingface.co/TalasCloud/NeoHorse-1-9B-Heretic-Polaris-Precision-GGUF). В папке `text` под `NEKKO_MODELS` сохраните веса под именем `NeoHorse_Precision.gguf` и рядом положите `Qwen3.5-9B.mmproj-Q8_0.gguf`. В имени модели используйте подчёркивание после NeoHorse. Выберите `local/NeoHorse_Precision`. Профиль использует 4 потока, 131072 позиции, Turbo4, DIO и проектор на CPU.

Старый каталог `text/NeoHorse-Polaris` с `.companions` поддерживается для ранее установленных профилей. Для нового варианта не создавайте второе имя. Проверка файлов — `python -B scripts/check-aio.py --sha256`.

TinyASR и Kokoro прогреваются на CPU. Файлы для распознавания установите через `python -B scripts/install-tinyasr.py` в `C:/AI/MODELS/audio/stt/tinyasr`. Проверены восемь синтетических команд на русском и английском. Физический микрофон не проверялся. Whisper CLI нужен только для проверки русского вокала в студии.

### Архивный вариант для сравнения

Для предыдущего профиля отдельно использовались два файла.

- `NeoHorse_1-9B-GSQ-RCO-IQ4_XS.gguf` — [веса автора](https://huggingface.co/abenzerps/NeoHorse-1-9B-Uncensored-GSQ-RCO-GGUF/blob/main/NeoHorse-1-9B-GSQ-RCO-IQ4_XS.gguf). Замените первый дефис на подчёркивание, иначе старый сканер пропускает файл как вспомогательный. SHA-256 `d465fb8b661122ed0309a27c467c6b866bfc9306737cef537e03a424e7eeeaff`. У этой копии смешанные веса, в заголовке GGUF указан IQ3_S.
- `Qwen3.5-9B.mmproj-Q8_0.gguf` — проектор изображений на CPU.

Выберите `local/NeoHorse-Polaris/NeoHorse_1-9B-GSQ-RCO-IQ4_XS` в Неко. В профиле модели задайте 131072 токена, один слот, 12 потоков, отключите рассуждения. Скрипт `apps/desktop/atomic/launch.py` фиксирует TurboQuant 4, Flash Attention, batch 1024, ubatch 512, генерацию без MTP и сэмплинг на Vulkan для оригинала. Для запуска необходим проектор. Проверка аргументов — `python -B scripts/polaris/test_launch.py`.

### Локальные калиброванные варианты

Поместите проверенный GGUF в подкаталог `.companions` рядом с исходной моделью. После сверки SHA-256 с результатом сборки запишите в UTF-8 файл `.companions/NeoHorse-active.txt` одно имя из `NeoHorse-EO.gguf`, `NeoHorse-Fit.gguf`, `NeoHorse-Fast.gguf`, `NeoHorse-Precision.gguf`, `NeoHorse-Hybrid.gguf` или `NeoHorse-Sprint.gguf`. Это локальные варианты. Веса в репозиторий не входят. При следующей загрузке лаунчер подставит выбранный путь в `-m`. ID чатов, оригинал и путь к проектору сохранятся. Удалите файл выбора или установите `NEKKO_NEO_ORIGINAL=1` до запуска для возврата к оригиналу. При некорректном выборе запуск прервётся.

### NeoHorse Precision на RX 580 2048SP

Для этого профиля нужны локальный GGUF с базовыми весами Fast, патчи 11 и 12 из [серии llama.cpp](../../patches/llama.cpp/series) и соответствующий `libllama.dll`. Обычный GGUF не содержит дополнительных матриц. Переименование файла не создаёт профиль. Патч ищет в GGUF дополнительные двумерные матрицы с окончанием `.prefill`, проверяет форму и типы. При обработке пакета из нескольких токенов он подставляет выбранные матрицы. На каждом одиночном шаге остаются исходные веса Fast. Поэтому значение последнего токена и повторное использование части запроса могут влиять на результат.

В локальной сборке есть 48 дополнительных Q6_K вместо Q4_K. Для их получения заново квантованы матрицы из BF16. На этапе загрузки лаунчер читает выделенную память адаптера через локальный счётчик Windows. Бюджет рассчитан на 8192 МиБ, около 4892 МиБ на движок без временной распаковки, 48 МиБ на пики при переключении, 600 МиБ целевого запаса и от 256 МиБ на ускорение префилла при загрузке дополнительных матриц. Варианты подобраны по тестам, качество не растёт монотонно с размером.

| Занято до запуска, МиБ | Матрицы Q6_K для префилла | Дополнительно, МиБ |
| --- | ---: | ---: |
| 1–1661 | 44 | 735 |
| 1662–2291 | 8 | 105 |
| Больше 2291 или нет данных | 0 | 0 |

В b13743 промежуточный вариант с 32 матрицами набрал 100/174 и 24/35 по таблице, а восемь матриц дали 103/174 и 26/35. В автоматическом выборе оставлены варианты 44 и 8 и базовый режим.

Патч 12 ограничивает только временную распаковку K/V через `NEKKO_T4_SCRATCH_MIB`. Из 2652 МиБ вычитаются занятая до старта память и дополнительные веса. Остаток округляется вниз до 16 МиБ, пределы от 0 до 1024 МиБ. Если чтение через CIM не удалось, лаунчер обращается к системной библиотеке PDH по примеру [FeraVolt №37](https://github.com/feravolt/nekko-agent/pull/37). Если оба счётчика недоступны, лаунчер не загружает дополнительные веса и отключает распаковку. При высокой нагрузке даже базовые веса могут оставить меньше 500 МиБ. Оценка действует на момент запуска. Для нового замера выгрузите и загрузите модель.

У IQ3_XXS включены 8 строк на группу вместо 4. Профиль сохраняет 4 потока CPU, DIO, лимит 1024 узла и проектор Q8 на CPU.

Проверены RX 580 2048SP и Xeon E5-2696 v3. Результаты по скорости и ограничения — в [журнале измерений](../../docs/perf-history.md). На других конфигурациях пороги памяти не проверены. Для отключения дополнительных матриц до запуска задайте `NEKKO_DISABLE_PRECISE_PREFILL=1`. Для полного возврата к предыдущему профилю укажите `NeoHorse-Fast.gguf` в файле выбора при наличии этих весов. Перед возвратом к движку без патча 11 смените файл выбора или удалите его.

### Перестановка весов Q4_K и Q6_K

Патч 04 адаптирует [однокарточный вариант Rosetta Valight](https://github.com/yuyoi/Rosetta-Valight/tree/4e7027c6e132bff56366bfb69823459eac976bf9/llama_patch) для Vulkan в b13792. Лицензия MIT находится рядом с патчем. Изменение касается копии весов в видеопамяти. GGUF остаётся исходным. Исходные настройки Valight используют 8 строк IQ3_XXS и 4 строки Q6_K. Профиль Wave64 ниже обрабатывает по 4 строки для обоих форматов. Перестановка IQ3 и режим INT8 отключены. Для переставленных весов требуется `GGML_VK_DISABLE_CODEGEN=1`, иначе сгенерированные операции могут прочитать данные в неверном порядке. Скрипт запуска выставляет его автоматически.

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

Все локальные профили llama.cpp в Неко получают `--load-mode dio`. В сборке Windows на патче 09 это также значение по умолчанию у `llama-server` и при создании стандартных параметров модели. Загрузчик mtmd читает веса проектора через тот же выровненный файловый ввод. Метаданные GGUF остаются за стандартным парсером. При недоступности прямого ввода сохраняется штатный резервный путь. Проверьте `opened with unbuffered I/O` для обоих файлов, а также `mtmd_backends: using CPU backend`. Явный `--load-mode` управляет основной моделью. Неко всегда запрашивает DIO и сбрасывает у дочернего процесса унаследованный запрет прямого чтения. Если диск не поддерживает прямое чтение, сохраняется резервное буферизованное чтение.

Для `sd-cli` и `sd-server` патч [diffusion-dio.patch](diffusion-dio.patch) включает выровненное чтение обычных файлов тензоров в Windows. Маркер успешного чтения — `Direct I/O tensor read OK`. Архивы и явно заданный mmap обрабатываются штатно. При ошибке чтения весь тензор перечитывается обычным потоком. Неко также не передаёт запрет DIO в sd-server и sd-cli. Эта настройка касается загрузки весов, она не меняет формат GGUF или тип KV-кэша.

### Выбор токена

У исходной NeoHorse включён `--backend-sampling`. Для локальных вариантов `NeoHorse-Fast.gguf` и `NeoHorse-Precision.gguf` используются 4 потока Xeon, выбор токена с `NEKKO_SPARSE_PENALTIES=1` на CPU, четыре волны для Q4_K и восемь для Q6_K. Размер пакета команд Vulkan ограничен 1024 узлами. `GGML_VK_SINGLE_SYNC` снимается. Для сравнения с настройками исходной модели без замены GGUF задайте `NEKKO_DISABLE_FAST_TUNING=1` до запуска и перезагрузите модель. Для проверки сэмплинга на Xeon задайте `NEKKO_DISABLE_BACKEND_SAMPLING=1`. Патч 10 использует [изменение llama.cpp для top-k](https://github.com/ggml-org/llama.cpp/pull/32458) и добавляет отдельный режим `NEKKO_SPARSE_PENALTIES=1`. Если перед top-k применяются только штрафы, не увеличивающие логиты, сохраняются кандидаты с запасом на размер окна повторов. В окне длины N штраф может затронуть максимум N различных токенов. Из k + N предыдущих кандидатов как минимум k сохранят оценку. При k + N > 128, поощрениях и неподходящем порядке обработки используется полная выборка. Короткая проверка на Windows после применения патчей — `python -B scripts/polaris/test-direct.py <llama.cpp> <stable-diffusion.cpp>`. Нужен g++ с поддержкой AVX2.

Для NeoHorse зафиксирован микробатч 512. Он сокращает резерв вычислительного буфера Vulkan с 400 до 200 МиБ и сохраняет 131072 позиции.

### GDN и TurboQuant4

Примените все строки [серии llama.cpp](../../patches/llama.cpp/series) по порядку на `7f5d6806d`. Запустите `build-valight.ps1` из инструкции выше. Нужны 12 файлов SPIR-V и лицензия. Обновляйте их вместе с DLL и `launch.py`. Скрипт правит временную копию исходника GDN и сохраняет оригинал Rosetta.

- При декодировании GDN объединяет девять подготовительных операций. Патч [gdn-precision.patch](gdn-precision.patch) воспроизводит `log1p`, суммирует квадраты по двум волнам по 64 значения и масштабирует после нормализации. На столбец состояния приходится 8 потоков. `NEKKO_DISABLE_GDN=1` отключает объединение.
- Патч 08 сохраняет порядок узлов подготовки GDN при переходе между префиллом, картинками и генерацией. Ограничение в один токен проверяется при запуске объединённого ядра. Без этого исправления первая картинка могла распознаться верно, а следующие давали пустые ответы или посторонний текст. Для регрессии отправляйте несколько разных картинок через один процесс сервера, вставив между сериями текстовый запрос.
- Для исходного GGUF у Q4_K и Q6_K оставлены 8 волн и порог GEMM 48. Профиль Fast меняет число волн только у Q4_K. С порогом 16 результат проверки падал с 86 до 85 на 174 запусках, включая прогоны без GDN. Четыре волны меняли ещё ряд ответов. В IQ3_S четыре строки делят загруженную часть входного вектора. Группы по 32 потока применяют четыре знака перед преобразованием в FP32. Для сравнения задайте `NEKKO_DISABLE_IQ3S=1`.
- Патчи 06 и 07 используют плотное размещение K/V для одного слота. При префилле от 128 запросов на блок и не менее 512 позиций новое ядро распаковывает Turbo4 в FP32 один раз на слой и блок. Временная память переиспользуется, до 1 ГиБ на 131072 позициях. Патч 12 делит работу по четырём независимым головам K/V на две или четыре группы, если все головы не помещаются в заданный предел. У каждой группы остаётся весь диапазон позиций и тот же FP32. На 131072 позициях на одну голову хватает 256 МиБ. Нужен шейдер `neo_t4_slice.spv`, для отключения задайте `NEKKO_DISABLE_T4_SLICE=1`. Если нет места даже для одной группы или при расширении расчётный запас меньше 256 МиБ, движок читает сжатые K/V напрямую. `NEKKO_T4_LOW_VRAM=1` всегда выбирает этот путь. Постоянный кэш K и V занимает 1056 МиБ.
- На одном входном токене от 2048 позиций включается специализированное ядро GQA. Оно делит работу по ключам, использует одну пару K/V для четырёх голов запроса и штатную редукцию split-K. Идея взята из [реализации для GCN](https://github.com/RushDelta/llama.cpp-mi25/commit/5bf82b3006bff335369088f6dceec5513e3cd12c). Здесь добавлены распаковка Turbo4 и параллельные суммы по 32 потока. При неподходящих размерах, масках или отсутствии SPIR-V используется штатный путь.
- `NEKKO_DISABLE_T4_PREFILL=1` и `NEKKO_DISABLE_T4_DECODE=1` раздельно отключают эти оптимизации. `NEKKO_TRACE_KV=1` печатает первые формы тензоров и выбор ядер в stderr. На длинном запросе проверьте строки `rows=0 expand=1` и `decoder=1`. Сравнивайте одинаковые запросы при пустом кэше и одинаковом количестве выходных токенов.


### Stable Diffusion и MOSS

Из [FeraVolt №37](https://github.com/feravolt/nekko-agent/pull/37) перенесена обработка нехватки памяти для Wan. При явной ошибке выделения памяти генератор сохраняет готовые сцены и уменьшает длительность оставшихся до одной секунды за фрагмент. Если не удаётся обработать и одну секунду, задача завершается с ошибкой. Проверены автоматические тесты, полный фильм на RX 580 не проверен.

В `scripts/polaris/ggml.patch` добавлен отдельный путь Q8_0 для проприетарного драйвера AMD, Wave64 и PCI ID 67df/6fdf. Плитка 64×128×32 с четырьмя волнами повторно использует веса для 128 токенов. Движок проверяет доступную память группы перед выбором ядра. Для контрольного прогона задайте `GGML_VK_DISABLE_POLARIS_Q8=1`. Сохраняйте автоматический выбор внимания и свёрток. Эксперимент с геометрией Flash Attention D=128 из Rosetta дал белое изображение на этом драйвере, поэтому его исключили из сборки.


## Сборка

База оболочки — feravolt/nekko-agent 80ee94b5a. Проверки движков проводились на переносимом пакете 0.12.1029.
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
   `c45ebc0f7c8f0e51e5d9fe5a6bada14e12fae065`. Примените через git apply патч
   `scripts/polaris/server.patch` к этому дереву для сборки HTTP-сервера MinGW. Скрипт diffusion.ps1 применит diffusion-dio.patch, для ручной сборки примените его отдельно. Включите сабмодуль ggml
   (`git submodule update --init --depth 1 ggml` в каталоге движка). В каталоге ggml
   выполните git apply с абсолютным путём к `scripts/polaris/ggml.patch`.
   Патч из сборки Atomic Chat Polaris ограничивает специальные настройки очереди
   картами GCN Wave64 с идентификаторами 67df и 6fdf.
4. Из корня выполните по очереди `pwsh -File scripts/polaris/daemon.ps1`,
   `python -B scripts/build-tinyasr.py`, `pwsh -File scripts/polaris/diffusion.ps1`, `pwsh -File scripts/polaris/whisper.ps1`.
   Если в переносимом комплекте MSVC 14.29, задайте `-CrtLib` для daemon.ps1 с путём
   к `VC/Tools/MSVC/14.44.35207/lib/onecore/x64` из Microsoft.VC.14.44.17.14.CRT.x64.OneCore.Desktop.base.
   Этот каталог нужен для статической линковки ONNX Runtime.
5. Соберите 7f5d6806d из чистого ggml-org/llama.cpp по `patches/llama.cpp/base-commit`.
   Примените `git apply` с абсолютным путём к каждому файлу из `patches/llama.cpp/series` в порядке списка.
   Файл содержит изменения Polaris и поддержку T2 по [MiniCPM5 Looped](https://github.com/punal100/MiniCPM5-Looped-512K)
   для MCPMLOOP_V1, блока 12–18, двух проходов с независимым KV. Применяется только проверенный адаптер.
   Для w64devkit GCC 16.2, Vulkan SDK с glslc и SPIRV-Headers (укажите префикс установки через CMAKE_PREFIX_PATH) и Ninja из каталога исходников движка

   ```powershell
   $flags = '-O3 -DNDEBUG -march=haswell -mtune=haswell -mstackrealign -fno-lto'
   cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release `
     "-DCMAKE_C_FLAGS_RELEASE=$flags" "-DCMAKE_CXX_FLAGS_RELEASE=$flags" `
     -DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON `
     -DLLAMA_BUILD_COMMIT=7f5d6806d-polaris `
     -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_OPENSSL=OFF `
     -DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=OFF -DGGML_VULKAN=ON -DGGML_OPENMP=ON
   ninja -C build -j 8 llama-server
   ```

   Для проверки установите `NEKKO_LLAMA_SOURCE` в абсолютный путь к репозиторию llama.cpp с базовым коммитом. Из корня Неко выполните `python -B patches/export.py --check`. Ожидаемое дерево после 20 патчей — `5ff60102f131507947832fdedf33d4d95b0ab687`.

   Вернитесь в корень Nekko. Передайте абсолютный путь к `build/bin` через `-Polaris`.
   Выполните `pwsh -File scripts/polaris/stage.ps1 -Prepare` (можно передать `-Polaris путь`),
   затем `pwsh -File scripts/polaris/stage.ps1`. Первый вызов заменяет исходные GPU-библиотеки,
   перепаковывает app.asar с новым интерфейсом и переключает канал GitHub. Второй ставит
   nekkod и графический движок. Для переноса нужны Start-Polaris.cmd, runtime и отдельно веса.
   Не включайте profile в дистрибутив.

## Проверка

Для аппаратной проверки выберите локальный профиль Precision. При свободной видеокарте выполните команду из корня. Проверка загружает модель дважды, записывает 6080 одинаковых входных токенов, сверяет 64 выходных ID и факт работы обоих разбиений. Запрос синтетический, сервер слушает только loopback.

```powershell
python -B scripts/polaris/test_turbo4.py runtime/resources/bin/atomic C:/AI/MODELS/text/NeoHorse-Polaris/NeoHorse_1-9B-GSQ-RCO-IQ4_XS.gguf
```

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
# Для установленного комплекта с NeoHorse, MOSS, E5 и Laya
python -X utf8 -B scripts/test-aio-cpu.py "$bin/nekkod.exe" --neohorse
# Для архивного комплекта без NeoHorse вместо --neohorse укажите --minicpm5.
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
7z a -tzip -mx=5 "outputs/Nekko-Polaris-$v-win-x64.zip" runtime Start-Polaris.cmd Install-Polaris.cmd Install-Polaris.ps1 README.md LICENSE VERSION.txt docs/aio-gpt.md docs/aio-gpt.sha256 scripts/check-aio.py scripts/install-tinyasr.py
7z t "outputs/Nekko-Polaris-$v-win-x64.zip"
7z t "outputs/Nekko-Polaris-$v-Setup.exe"
pwsh -File scripts/polaris/feed.ps1
```

Загрузите EXE, ZIP, latest.yml, whats-new.json и SHA256SUMS.txt в один релиз aktalascloud/nekko-agent.
Для проверки обновлений нужен опубликованный стабильный релиз с меткой Latest.
При обновлении списка Kilo пересобирайте оболочку и nekkod вместе.
