# FeraVolt AIO · модели для Windows

Комплект FeraVolt для Windows x64. [Установщик и движки](https://github.com/feravolt/nekko-agent/releases/latest) рассчитаны на процессор с AVX2 и Radeon RX 6700 XT с 12 ГБ памяти. Устанавливайте только нужные группы. Движки входят в установщик. Веса скачиваются отдельно по Вашему выбору.

## Загрузка по группам

[Каталог на Hugging Face](https://huggingface.co/FeraVolt/Nekko-AIO-Models) открывается из установщика, приветственного окна и настроек движков. В нём указаны источники, назначение моделей и условия использования. Веса не входят в установщик. Для ручной загрузки выберите файл в каталоге и сохраните его по указанному пути.

Из папки исходников своей версии запустите Python 3.11 или новее. Для озвучки нужен Python 3.13 x64. Первая команда только показывает размеры групп. Остальные скачивают выбранные файлы, в том числе с серверов авторов.

```powershell
py -3.13 -B scripts/download-aio.py --list
py -3.13 -B scripts/download-aio.py chat vision agents
py -3.13 -B scripts/download-aio.py voice
py -3.13 -B scripts/install-tiny-vanya.py
```

Параметр `--all` выбирает все группы. Проверка SHA-256 проходит до установки каждого файла. Если файл отличается или доступна только ссылка на исходник, программа сохранит остальные загрузки и вернёт ненулевой код. Строка `Manual` означает, что точную версию нужно найти отдельно. Исходники без конвертации могут не подойти. Не удаляйте рабочие файлы до проверки.

1. Создайте папку `C:\AI\MODELS`. Все пути ниже начинаются в ней.
2. Сверьте названия и папки с [перечнем 42 файлов и их SHA-256](aio-gpt.sha256). В каждой группе с поиском по маске оставьте один вариант модели. Для видео, звуков и музыки нужен [FFmpeg](https://ffmpeg.org/download.html) с libx264, AAC и libmp3lame в `C:\Windows\ffmpeg.exe`.
3. Перезапустите приложение. Проверьте нужную команду из [руководства](feravolt.md). Каталог доступен в мастере и в настройках моделей под заголовком «Движки».

Основной набор включает 42 файла с моделями, настройками и кодом, а также пять файлов с условиями использования. Из них 41 хранится в [едином репозитории](https://huggingface.co/FeraVolt/Nekko-AIO-Models), ещё пять скачиваются у авторов. Вручную нужно получить только LoRA для Wan. Сверьте условия отдельных моделей до загрузки. Лицензия Неко на веса не распространяется.

## Калибровки R1 для RX 6700 XT

При калибровке медиамоделей на RX 6700 XT ориентиром были 8 ГиБ видеопамяти. Для Muse Glimmer этот ориентир не использовался. При обычном запуске Неко не ограничивает объём видеопамяти по результатам калибровки.

[Профили и замеры](https://huggingface.co/FeraVolt/Nekko-RX6700XT-Calibration) · [Параметры тестов в JSON](https://huggingface.co/FeraVolt/Nekko-RX6700XT-Calibration/blob/89bf96281639ca174d3a0a16ad2bae1d55f3ec2c/rx6700xt.json). В JSON записаны условия замеров. Неко не загружает его при запуске. Для R3, E5 и Laya доступны откалиброванные веса. Файлы E5 и Laya можно заменить при закрытом приложении.

## Muse Glimmer

Положите модель в `text\Muse-Glimmer-1.5`. Для чата достаточно первого файла. Для распознавания изображений добавьте в ту же папку проектор. Сохраните имена файлов.

- [Скачать Muse Glimmer 1.5 30B · FeraVolt R3 · GGUF, 12,20 ГиБ](https://huggingface.co/FeraVolt/Muse-Glimmer-1.5-30B-Uncensored-R3-RDNA2-GGUF/resolve/146307bba0be46487432812736ea77c9387ae1ff/Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2-R3.gguf?download=true)
- [Проектор INT4](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/6694af86a90ebeefcfa8d7704a9e71e23487b7fa/text/Muse-Glimmer-1.5/mmproj-Muse-Glimmer-1.5-30B-INT4.gguf)

[Карточка R3 на Hugging Face](https://huggingface.co/FeraVolt/Muse-Glimmer-1.5-30B-Uncensored-R3-RDNA2-GGUF) · [Как пересобрать из BF16](../scripts/muse/README.md) · [Сравнение R3, R2 и GSQ](perf-history.md#feravolt-windows-0121022-feravolt3--matched-muse-runs-and-the-128k-boundary-2026-12-28)

Контрольная сумма SHA-256 модели R3 — `75db1092cdb3903760ffafbef90bed16411c0f0fc0ce92e5517aa569d7f68906`. R3 — смешанная квантизация IQ2_S. Все 52 выходные матрицы внимания пересчитаны из исходных весов BF16 в Q6_K. Проектор доступен в общем наборе. Веса E5 и Laya доступны в калибровке FeraVolt.

После перезапуска Неко выберет R3 для нового профиля. В существующем профиле откройте «Настройки → Основные → Новые чаты» и выберите «Muse Glimmer 1.5 · R3». Для R3 не нужны другие сборки Muse, исходники BF16 и черновая модель.

Если свободной ОЗУ хватает на два файла R3, Atomic использует `mmap`, чтобы повторно читать модель из кеша Windows. В остальных случаях движок выбирает способ чтения сам. Переменная `NEKKO_MUSE_LOAD_MODE` принимает `dio`, `mmap` и `auto`. Указанное вручную значение имеет приоритет. Контекст растёт с 4096 до 131 072 токенов. Кеш Q8_0, один запрос за раз, зрение работает на ЦП.

## E5 · Laya

Оба помощника работают на ЦП. При включённом автозапуске локального сервера Неко подготавливает их в фоне. Большие модели загружаются по запросу.

- В `embeddings/multilingual-e5-small` сохраните [калибровку E5 R1](https://huggingface.co/FeraVolt/Multilingual-E5-Small-RU-EN-Q8-ONNX/resolve/1618e0603313512f507fe0f045760286fb2952f1/model_int8.onnx) под именем `model_int8.onnx` и [tokenizer.json](https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx/tokenizer.json). Размер вектора равен 384.
- Сохраните [калибровку Laya R1](https://huggingface.co/FeraVolt/Laya-Multilingual-RU-EN-Q8-ONNX/resolve/3aa3ed0eba48fd0e3882f537293371998fec914b/model_fp16.onnx) в `decision/laya-multilingual` под именем `model_fp16.onnx`. Из [релиза Laya](https://github.com/nekko-labs/nekko-agent/releases/tag/decision-models-v1) скачайте четыре файла с префиксом `laya-multilingual.` в `decision/laya-multilingual`. Уберите префикс. Нужны `config.json`, `rl_agent_config.json`, `tokenizer_config.json` и `tokenizer.json`. См. [принятие решений](decision-models.md).

В R1 квантизована таблица токенов. Для частых токенов оставлены точные значения. Остальные слои E5 используют FP32, Laya — FP16. Названия файлов сохранены для совместимости. Закройте Неко перед заменой весов и запустите снова. Для пересборки возьмите оригинальные файлы в отдельной папке, включая [E5 UINT8](https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model_uint8.onnx) для сравнения и FP16 из релиза Laya. В папку результатов положите [E5 FP32](https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model.onnx) под именем `e5-source.onnx`. Запустите `python -B scripts/calibrate-helpers.py RESULTS ORIGINALS e5 laya` с NumPy, ONNX, ONNX Runtime и Tokenizers. Для повторного запуска нужна чистая папка результатов.

## Juggernaut Turbo V2

Для точной замены фона скачайте [MODNet FP32 для ONNX](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/acc6db36fd5134db2776984fa1d4ba2b5ab76882/detailers/matting/modnet.onnx) (Apache-2.0). Сохраните как `detailers/matting/modnet.onnx`. Приложите портрет, затем пейзаж. Напишите «Объедини фото. Человек с первого, фон со второго». Этот режим обходит диффузию, оставляет лицо и одежду с исходного снимка и подгоняет второй снимок под размеры первого. Если маску построить нельзя, приложение сообщит об этом.

Поместите [tokenizer.json](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT/resolve/main/tokenizer/tokenizer.json) в `images` рядом с GGUF. Сверьте хеш с манифестом.

Модель [Kandoo](https://huggingface.co/Kandoo/Juggernaut-Moss-Turbo-Version-2/tree/fbbcabca46562d8833e698ad7ab6a5aba689d753) включает адаптер Turbo. Для генерации и правки нужны GGUF, токенизатор, энкодер и VAE. Для обработки лиц и увеличения установите группу `restore`.

| Папка | Что искать | Источник |
| --- | --- | --- |
| `images` | Juggernaut MOSS Turbo V2 Q8_0 LSQ | [Скачать GGUF](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/9902c90d8524aaab76dd59d212155c243f203f60/images/Juggernaut-MOSS-Turbo-v2-Q8_0-LSQ.gguf) |
| `text` | Qwen3.5 9B Heretic 2.1 MOSS TE Q8_0 ACTCAL | [Скачать энкодер](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/b818e5f7d35023eda18aac5ba2073c7cb3675caf/text/Qwen3.5-9B-Heretic2.1-MOSS-TE-Q8_0-ACTCAL.gguf) |
| `vae` | Flux2 VAE FP32 | [Скачать VAE](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/6694af86a90ebeefcfa8d7704a9e71e23487b7fa/vae/flux2-vae-FP32-original-2026-11-17.safetensors) |
| `detailers/faces` | Три ONNX для поиска лиц, проверки сходства и восстановления | [YuNet 2023mar](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), [SFace 2021dec](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), [GPEN BFR 512](https://github.com/facefusion/facefusion-assets/releases/download/models-3.0.0/gpen_bfr_512.onnx) |
| `detailers/restoration` | 1× GaterV3 Restore FP32 ONNX | [Phhofm](https://github.com/Phhofm/models/releases/tag/1xgaterv3_r_restore), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `upscalers` | ClearReality V1 Normal FP32 ONNX | [Kim2091](https://huggingface.co/Kim2091/ClearRealityV1) |

Команда `py -3.13 -B scripts/download-aio.py photo restore` скачает комплект с энкодером ACTCAL и моделями обработки. Для улучшения готовых фото достаточно группы `restore`. [Детейлеры](https://huggingface.co/FeraVolt/Nekko-AIO-Models/tree/main/detailers) и [апскейлер](https://huggingface.co/FeraVolt/Nekko-AIO-Models/tree/main/upscalers) есть в общем каталоге. GPEN загружается по ссылке на исходный файл. При повторе Неко использует исходное разрешение и сохранённую настройку увеличения.

## Wan 2.2

Для финальной обработки нужны также модели лиц, GaterV3 и ClearReality из раздела Juggernaut Turbo V2.

- `video` · [Wan 2.2 TI2V 5B Turbo GGUF](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/7a954b644348d75f864e181d2376d39c5db86586/video/wan22-ti2v-5b-turbo-Q3_K-Q4_0-Q4_1-Q6_K-GSQ-RCO-Vulkan-2026-11-17.gguf), смешанная квантизация GSQ-RCO.
- `text` · [UMT5 XXL GGUF](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/7a954b644348d75f864e181d2376d39c5db86586/text/umt5-xxl-encoder-Q3_K-Q4_K-Q6_K-GSQ-RCO-Vulkan-2026-11-17.gguf).
- `loras` · [DR34ML4Y TI2V 5B V1](https://civitai.com/models/1811313?modelVersionId=2099309), вес 1,0. Войдите в Civitai и [переименуйте файл по инструкции](https://huggingface.co/FeraVolt/Nekko-AIO-Models/blob/main/loras/README.md).
- `vae` · [Wan 2.2 VAE](https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/6694af86a90ebeefcfa8d7704a9e71e23487b7fa/vae/wan22-vae-FP16-original-2026-11-17.safetensors) для входного изображения.
- [Потоковый LightVAE Pro](https://huggingface.co/FeraVolt/Nekko-AIO-Models#video) · файлы start.onnx, step.onnx и weights.bin поместите в общую подпапку из перечня.
- `detailers/interpolation` · [RIFE v4.6](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029). Сохраните файлы flownet.param и flownet.bin вместе в подпапке из перечня.
- `detailers/lipsync` · [Wav2Lip GAN 96](https://github.com/facefusion/facefusion-assets/releases/download/models-3.0.0/wav2lip_gan_96.onnx) для синхронизации речи. Проверьте [ограничения автора](https://github.com/Rudrabha/Wav2Lip) до использования.

## ACE-Step 1.5 Turbo

- Для музыки до 5 минут и русского вокала достаточно [ACE-Step 1.5 Turbo Q8_0 для audio.cpp](https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/b0cc520b36ebcf0434a97184224a670677379895/ACE-Step1.5-GGUF/turbo/ace-step-1.5-turbo-q8_0.gguf). Положите файл в `music/ace-step-1.5/turbo`. Для автоматической проверки слов установите Whisper.

## Tiny Vanya · TinyASR · SA3

- Диктовка и разговор · из корня репозитория запустите `python -B scripts/install-tinyasr.py`. Скрипт скачает [TinyASR, TinyLID и Silero VAD](https://huggingface.co/TelegramMessenger/TinyASR/tree/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239/models), сверит SHA-256 архивов и распакованных файлов, затем сохранит их в `audio/stt/tinyasr`. Нужны три файла — en-ru-uk.tzf, tinylid.bin и silero_vad.onnx. Оба языка распознаются на ЦП. Включите «Авто» для повтора онлайн при ошибке или «Только на ПК», чтобы не отправлять аудио.
- Только для проверки русского вокала в песнях · [Whisper large v3 turbo Q8_0](https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin) в `audio/stt`.
- Для чтения вслух, разговора и озвучки видео скачайте женский голос [Tiny Vanya F1](https://huggingface.co/region23/tiny-vanya/tree/4c2bd5ccae1fd397c192d4bcb2d9962a2c6acc20) у автора. Сохраните файлы `onnx/f1.onnx`, `onnx/f1.json`, `code/tiny_vanya-0.4.14-py3-none-any.whl`, `LICENSE`, `NOTICE` и `LICENSE-Dialogs-OpenRAIL.md` с той же структурой в `audio/tts/tiny-vanya`. Подготовьте окружение командой `py -3.13 -B scripts/install-tiny-vanya.py` из корня проекта. Нужен Python 3.13 x64 с pip. Установщик сверит SHA-256 модели, конфигурации и пакета автора. Зависимости pip загрузит отдельно в `audio/tts/tiny-vanya/packages`. На веса и словарь распространяются условия [Dialogs OpenRAIL](https://huggingface.co/region23/tiny-vanya/blob/main/LICENSE-Dialogs-OpenRAIL.md). После установки перезапустите приложение. В разделе «Голос и аудио» можно прослушать женский голос на обоих языках, задать скорость и выразительность.
- Звуковые эффекты · **Powered by Stability AI**. Группа [sfx](https://huggingface.co/FeraVolt/Nekko-AIO-Models#sfx) включает SA3 Small SFX DiT и SAME в локальной калибровке GSQ-RCO, conditioner, энкодер и словарь T5Gemma. См. [условия Stability AI](https://huggingface.co/FeraVolt/Nekko-AIO-Models/blob/main/audio/sfx/LICENSE.md) и [Gemma](https://gemma.ai/resources/terms/).
- [Дополнительные голосовые модели](https://huggingface.co/FeraVolt/Nekko-AIO-Models/tree/main/audio/voice-packs) для расшифровки файлов и изменения тембра доступны отдельно. Установите полные пакеты с библиотеками из настроек голоса.

## Проверка комплекта

Из исходников этой версии с Python 3.11 или новее запустите `python -B scripts/check-aio.py`. Добавьте `--sha256` для проверки содержимого. Программа читает только перечисленные файлы на этом ПК. Пропуски необязательных моделей допустимы для частичной установки. Проверка не устанавливает программы и не проверяет зависимости Tiny Vanya.
