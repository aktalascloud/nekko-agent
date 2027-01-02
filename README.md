# Nekko Polaris · RX 580 8 GB

[Русский](#ru) · [English](#en) · [Патчи / Patches](patches/README.md) · [Замеры / Benchmarks](#bench) · [Windows x64](https://github.com/aktalascloud/nekko-agent/releases/latest) · [NeoHorse Precision + Q8](https://huggingface.co/TalasCloud/NeoHorse-1-9B-Heretic-Polaris-Precision-GGUF)

**0.12.1040 · NeoHorse Precision** · RX 580 2048SP, Turbo4 128K, 2048 → 128. Префилл / prefill **191.17** · генерация / decode **30.16** ток/с. Первый прогон / first run. [Все замеры / Results](docs/perf-history.md#january-2027--windows-polaris)

**0.12.1040** · [FeraVolt #73](https://github.com/feravolt/nekko-agent/pull/73) · [Nekko #6444](https://github.com/nekko-labs/nekko-agent/pull/6444) · [Vulkan #36588](https://github.com/ggml-org/llama.cpp/pull/36588) + [#36602](https://github.com/ggml-org/llama.cpp/pull/36602)

В меню моделей обновлены выбор и подтверждение модели. При сбое обновления Nekko сохраняет установленный движок. Обработка RGB использует AVX2, а распознавание речи повторно использует состояния общих префиксов. Избранное доступно вверху. Восстановление фотографии отделено от повторной генерации. Модели NeoHorse на этом ПК и в LAN выбираются отдельно.

The picker confirms model selection. A failed update preserves the installed engine. Media uses AVX2 RGB packing and TinyASR caches matching decoder prefixes within one utterance. Photo restoration stays separate from generation retries. The built-in and LAN NeoHorse providers remain independent.

<a id="ru"></a>

## Русский

**Локальный агент для Radeon RX 580 2048SP с 8 ГБ видеопамяти.** Основная модель NeoHorse Precision — модификация Heretic с ослабленными отказами (uncensored). Она работает на вашем ПК через Vulkan. В одном приложении можно поручить агенту работу с файлами и кодом, собрать рой помощников, обсудить фото голосом и создать изображение, ролик или музыку.

Бесплатные модели Kilo и второй компьютер в LAN подключаются по выбору. У внешних провайдеров свои ограничения и правила. Для работы без передачи запросов за пределы ПК выберите локальную модель, локальную речь и автономный режим. Проверяйте разрешения на команды, файлы и сетевые действия.

### Быстрый старт

1. Скачайте [установщик](https://github.com/aktalascloud/nekko-agent/releases/download/v0.12.1040/Nekko-Polaris-0.12.1040-Setup.exe) или [портативный ZIP](https://github.com/aktalascloud/nekko-agent/releases/download/v0.12.1040/Nekko-Polaris-0.12.1040-win-x64.zip). Закройте Неко перед обновлением. Сверьте [SHA-256](https://github.com/aktalascloud/nekko-agent/releases/download/v0.12.1040/SHA256SUMS.txt). Установщик без цифровой подписи.
2. Скачайте [веса](https://huggingface.co/TalasCloud/NeoHorse-1-9B-Heretic-Polaris-Precision-GGUF) отдельно. Положите `NeoHorse_Precision.gguf` и `Qwen3.5-9B.mmproj-Q8_0.gguf` в `C:\AI\MODELS\text`. Для речи и медиа см. [каталог моделей](docs/aio-gpt.md). Распознавание устанавливается командой `python -B scripts/install-tinyasr.py` из папки приложения. Для озвучки установите [Tiny Vanya F1](docs/aio-gpt.md#tiny-vanya--tinyasr--sa3) отдельно.
3. Запустите `Start-Polaris.cmd`. Выберите NeoHorse Precision. Профиль хранится в `profile`. Команда `python -B scripts/check-aio.py --sha256` проверяет полный комплект Precision с медиа. Для обычного чата все медиафайлы не нужны.

### Что входит в сборку

**Основа Nekko Agent** — чат, код, работа с папками и Git, инструменты, правила доступа, автоматизации, веб-задачи с подтверждениями, подключаемые сервисы, локальный API, CLI и MCP. Поддерживаются вложения, управление контекстом и выбор основной модели.

**Из [FeraVolt](https://github.com/feravolt/nekko-agent/tree/main/patches)** — русский интерфейс, каталог AIO, голосовой диалог, рой и память RSI. Рой сохраняет готовые ответы и может взять замену из выбранного резерва. RSI ищет заметки по смыслу, показывает использованную память у ответа и позволяет её очистить. В [FeraVolt №62](https://github.com/feravolt/nekko-agent/pull/62) добавлен локальный журнал опыта. Решение становится навыком после трёх успешных проверок в разных ответах. После ошибки или изменения решения отсчёт начинается заново.

### Состав Polaris

[Реестр патчей](patches/README.md) перечисляет назначение каждого изменения. В текущей ветке 4 сводных патча приложения, 20 для llama.cpp, 9 для stable-diffusion.cpp и 4 для TinyASR. Ещё 4 правки применяются при сборке Valight, графического сервера и ggml. В релизе 0.12.1034 те же изменения графического движка были разбиты на 13 патчей. Также был дополнительный переключатель Flash Attention, выключенный по умолчанию. Папка `atomic` сохранена для запуска llama.cpp. DeskDive подключается отдельно как MCP по требованию.

**Изменения Polaris поверх FeraVolt**

- **Текст и зрение.** На RX 580 работает llama.cpp bed7848a1 с Vulkan. NeoHorse Precision загружается из одного GGUF, проектор Q8 работает на CPU. Доступны отключение рассуждений и бюджеты 256, 1 024, 4 096 и 8 192 токена. Штатное окно 131 072, TurboQuant 4 для K/V, без MTP и Loop T2. Сохранена совместимость со старым размещением весов и экспериментальным MiniCPM5.
- **Быстродействие.** Xeon Haswell AVX2, Vulkan GCN Wave64, Valight, оптимизации GDN и GQA, выбор блоков IQ3 по длине ввода, быстрый top-k со штрафами, контрольные точки и прямое чтение весов DIO. Дополнительные матрицы Q6_K для префилла подбираются по свободной VRAM. Загрузка изображения и чата на GPU разделена.
- **Рой и резерв.** Семь локальных ролей, до трёх ролей LAN, пять бесплатных Kilo с индивидуальными параметрами. Laya выбирает до трёх участников из отмеченных, остальные могут заменить выбывших. Ответы выводятся по мере готовности. Первый фрагмент и итог видны сразу, промежуточные обновления объединяются. Внешний провайдер получает переданный ему текст.
- **LAN.** [OpenAI-совместимый API](docs/aio-gpt.md#lan) с **NeoHorse LAN** (`local/NeoHorse_Precision`) или Glimmer (`glimmer-open-gsq`) доступен в основном чате и рое. В **Рой → LAN** можно параллельно подключить удалённую NeoHorse, Glimmer и модель на этом ПК. У каждого участника своя роль. Секреты и адрес вашей машины в комплект не входят.
- **Медиа.** stable-diffusion.cpp с [9 патчами](patches/stable-diffusion.cpp/series), DIO и ядрами Q8 для Polaris. Juggernaut MOSS Turbo v2 Q8_0 LSQ и LoRA для изображений, MODNet для фона, восстановление лиц и увеличение, Wan 2.2 и RIFE для видео, Wav2Lip для синхронизации губ. При нехватке памяти Wan сокращает оставшиеся сцены. ACE-Step 1.5 Turbo Q8 экономит VRAM и повторяет задание на CPU при ошибке выделения памяти. SA3 создаёт эффекты.
- **Речь.** TinyASR, TinyLID и Silero VAD на CPU для русской и английской речи, женский голос Tiny Vanya F1 с регулировкой скорости, высоты и выразительности. Видеокарта остаётся доступной для чата. Whisper CLI сохранён для проверки русского вокала. В режиме «Авто» при сбое возможна отправка аудио разрешённому онлайн-сервису.
- **Установка.** Отдельные профиль, ярлык, канал обновлений и портативный комплект Polaris. Сохраняются выбранная модель, доступ к локальному каталогу и счётчики контекста. Сборочные инструкции и патчи находятся [в репозитории](scripts/polaris/README.md).

<a id="en"></a>

## English

**A local Windows agent for the Radeon RX 580 2048SP with 8 GB VRAM.** NeoHorse Precision is an uncensored Heretic model with reduced refusals. It runs locally on Vulkan. Use the agent for files, coding, Git, scheduled work, approved browser tasks, voice conversations, swarm reviews and media generation.

### Getting started

1. Close Nekko and download the [unsigned installer or portable ZIP](https://github.com/aktalascloud/nekko-agent/releases/latest). Verify the file against SHA256SUMS.txt.
2. Download the [model and projector](https://huggingface.co/TalasCloud/NeoHorse-1-9B-Heretic-Polaris-Precision-GGUF) separately. Put `NeoHorse_Precision.gguf` and `Qwen3.5-9B.mmproj-Q8_0.gguf` in `C:\AI\MODELS\text`. The [model guide](docs/aio-gpt.md) lists optional files. Run `python -B scripts/install-tinyasr.py` in the application directory to install speech recognition. Install [Tiny Vanya F1](docs/aio-gpt.md#tiny-vanya--tinyasr--sa3) separately after reviewing the Dialogs OpenRAIL terms.
3. Run `Start-Polaris.cmd` and select NeoHorse Precision. The profile lives in `profile`. Run `python -B scripts/check-aio.py --sha256` to check the full Precision and media set. Basic chat only needs the chat files.

### Features and origin

**Nekko Agent** provides chat, projects, Git, scoped permissions, automations, web tasks, connectors, context management, local API, CLI and MCP. **FeraVolt** adds the Russian UI, AIO model guide, voice mode, swarm recovery, per-reply RSI memory and the Windows media tools. [FeraVolt #62](https://github.com/feravolt/nekko-agent/pull/62) adds a local journal. Three successful checks in separate turns promote a solution to a skill. A failed check or a changed solution resets the count.

### Polaris components

The [patch inventory](patches/README.md) covers 4 application diffs, 20 llama.cpp patches, 9 stable-diffusion.cpp patches, 4 TinyASR patches and 4 build-time changes for Valight, the image server and ggml. Release 0.12.1034 split the same image engine changes into 13 patches and included a disabled Flash Attention tuning override. The `atomic` directory hosts the llama.cpp launcher. DeskDive is a separate on-demand MCP server.

**Polaris changes and supported configurations**

- **Chat and vision.** Vulkan llama.cpp bed7848a1, a single Precision GGUF, CPU Q8 projector and 131,072 positions with TurboQuant 4 K/V. Reasoning can be off or capped at 256, 1,024, 4,096 or 8,192 tokens. MTP and Loop T2 are off. Legacy layouts and experimental MiniCPM5 remain supported.
- **Performance.** Haswell AVX2, GCN Wave64, Valight, GDN and grouped-query attention optimizations, length-aware IQ3 tiles, sparse top-k penalties, prompt checkpoints and Windows direct I/O. The launcher budgets extra Q6_K prefill matrices against available VRAM and keeps chat and image workloads from occupying the card together.
- **Swarm and fallback.** Seven local roles, three LAN roles and five Kilo Free choices with model-specific sampling. Laya can select up to three active reviewers and use checked reserves on failure. The UI streams partial results and batches intermediate updates. E5 supports semantic recall. RSI notes can be inspected and cleared.
- **LAN.** Use **NeoHorse LAN** (`local/NeoHorse_Precision`) or Glimmer (`glimmer-open-gsq`) as the main model or a swarm worker via a private OpenAI-compatible endpoint. The LAN swarm runs remote NeoHorse, Glimmer and the local model in parallel, one role per checked participant. LAN and Kilo receive the content sent to them. Kilo pricing, availability and provider restrictions can change. Choose offline mode and local speech to keep prompts and audio on this PC.
- **Media.** [9 stable-diffusion.cpp patches](patches/stable-diffusion.cpp/series), Polaris Q8 kernels and DIO. Juggernaut MOSS Turbo v2 Q8_0 LSQ, LoRA, MODNet, face restoration and upscaling, Wan 2.2 video, RIFE interpolation and Wav2Lip. Wan shortens pending scenes under memory pressure. ACE-Step 1.5 Turbo Q8 uses a Vulkan memory saver and retries on CPU after allocation failure. SA3 generates sound effects.
- **Voice.** CPU TinyASR with TinyLID and Silero VAD for Russian and English dictation and voice chat. Tiny Vanya F1 reads replies with adjustable speed, pitch and intonation. Whisper CLI stays available for sung Russian lyrics. Auto mode can retry through an allowed online speech provider.
- **Distribution.** Separate Polaris profile, shortcut and update feed, portable ZIP, local model picker and context counters. [Build instructions](scripts/polaris/README.md) and [patch map](patches/README.md).

**Kilo Free** · Solar Mini 4.5, Beam 1.0, Nemotron 3.5 Super VL, Nemotron 3.5 Lightning, Nemotron 3 Nano Omni 30B A3B Reasoning. [Каталог / Roster](apps/desktop/src/atomic/kilo-models.json). Доступность меняется. Availability may change.

<a id="bench"></a>

## Замеры / Benchmarks

RX 580 2048SP 8 GB · Xeon E5-2696 v3 · Windows x64. Один результат на модель или цепочку. One result per model or pipeline. [Условия / Method](docs/perf-history.md#polaris-voice-on-cpu-2026-12-30).

| Модель / Model | Условие / Workload | Результат / Result |
| --- | --- | ---: |
| NeoHorse Precision · 0.12.1036 | Окно / capacity 131,072 · 2,048 in + 128 out · bench-neo.py --chat --reuse | 185.69 prefill / 29.92 decode tok/s |
| NeoHorse Precision · Turbo4 ‡ | Полное окно / full window, 130,944 in + 128 out, 44 Q6_K | 60.13 prefill / 18.99 decode tok/s |
| MiniCPM5 FIT IQ3_XXS † | 3 коротких запроса / 3 short prompts, 128K configured | 41.13–41.43 tok/s |
| E5 small INT8 | 11 × 1 embedding, CPU, median | 6.11 ms |
| Laya multilingual FP16 | English account intent, 5 warm calls, CPU, median | 60.08 ms |
| TinyASR | 8 RU/EN clips, CPU median, 3 timed passes during compilation | 87.65 → 82.15 ms · 8/8 unchanged, 7/8 correct |
| Whisper Large v3 Turbo Q8 † | Same commands, Vulkan, median | 942.0 ms · 8/8 |
| Tiny Vanya F1 · CPU | RU 2.827 s speech, warm · median of 3 | 112.88 ms |
| Juggernaut MOSS Turbo v2 Q8_0 LSQ | 512 × 512, 8 steps, median sampling (3), RX 580 | 38.30 s |
| Wan 2.2 + RIFE † | 1 s, 1280 × 720, 24 fps | 212.5 s |
| ACE-Step 1.5 Turbo Q8 | Vulkan, 4 s requested, 5.12 s WAV | 116.46 s |
| SA3 Small | 2 s WAV, 8 steps | 9.25 s |

На 0.12.1036 ответы совпали с контрольными (11/12, 20/27, три поиска в таблицах из трёх). При повторном использовании префикса обработаны 2 из 2050 токенов за 113,06 мс против 11 075,98 мс без кеша, ответ совпал. Это не ускоряет новый текст. Полное окно измерялось ранее.

On 0.12.1036 the control answers matched (11/12, 20/27 and 3/3 lookups). Prefix reuse processed 2 of 2050 tokens in 113.06 ms vs 11075.98 ms uncached with identical output. This saves work only for shared prefixes. The full-window measurement is historical.

‡ NeoHorse — архивный замер на b13792. † Архивные проверки. MiniCPM5 тестировалась с коротким вводом, NeoHorse заполнила все 131 072 позиции. Эти скорости нельзя сравнивать напрямую. Во время замеров CPU и аудио шла компиляция. Проверены синтетические команды без микрофона. Для LAN и Kilo нет сопоставимых локальных замеров.

‡ NeoHorse was measured previously on the older b13792 binary. † Historical runs. MiniCPM5 used short prompts while NeoHorse filled all 131,072 positions. Their rates are not directly comparable. CPU and audio timings overlap compilation. Voice inputs were synthetic, with no microphone test. LAN and Kilo have no comparable on-device figures.

[Исходный Nekko / Upstream](https://github.com/nekko-labs/nekko-agent) · [FeraVolt](https://github.com/feravolt/nekko-agent) · [Polaris releases](https://github.com/aktalascloud/nekko-agent/releases) · [MIT](LICENSE) · [Сторонние компоненты / Credits](ASSETS.md) · [Товарные знаки / Trademarks](TRADEMARKS.md)

Независимый форк. Права на названия и символику регулируются отдельно. Independent fork. The MIT license covers the code, not our names and marks. Model weights have separate terms.
