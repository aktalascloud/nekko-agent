# Модели Nekko Polaris для RX 580

## Выбор модели и глубины рассуждения

Откройте список в чате. В колонке «Локально» доступны NeoHorse и подключённая LAN. Сервер LAN получает контекст, если вы выбираете его основной моделью. В «Рое» LAN выполняет до трёх ролей. На этом ПК остаются семь ролей, в Kilo доступны пять моделей.

У NeoHorse Precision по умолчанию отдельное рассуждение выключено. Внизу меню доступны уровни «Низкая» (256 токенов), «Средняя» (1024), «Высокая» (4096) и «Очень высокая» (8192). Это верхние пределы для рассуждений внутри общего контекста. Более длинное рассуждение может увеличить время до ответа.

## LAN

**NeoHorse LAN** подключается отдельно. Задайте провайдера OpenAI-compatible с идентификатором `neo-lan`, адрес API частной сети IPv4 с окончанием `/v1` и его собственный ключ. В каталоге сервера должна быть `local/NeoHorse_Precision`. Выберите её в группе **NeoHorse LAN** для основного чата или нажмите **Рой → LAN** для консультации. Удалённая NeoHorse анализирует, Glimmer выполняет задачу, локальная модель проверяет результат независимо. Отмеченные участники получают вопрос одновременно. Если один недоступен, рой использует успешные ответы остальных. Основная модель не меняется. Глубина рассуждений основной модели передаётся ролям только при совпадении провайдера и модели. Инструменты рою не передаются.

Основной чат передаёт серверу контекст чата. Работники роя получают вопрос и инструкцию роли без местного журнала. При сбое помощников автоматической отправки другому провайдеру нет. Используйте доверенную сеть или HTTPS, поскольку HTTP передаёт текст и ключ открыто.

### Glimmer

Для подключения второго ПК нужен включённый провайдер OpenAI-compatible с идентификатором `lan`, ключом и адресом API в частной сети IPv4 с окончанием `/v1`. Сервер должен отдавать `glimmer-open-gsq` в списке моделей. При HTTP ключ и текст передаются без шифрования. Используйте доверенную сеть.

- Для обычного чата выберите **LAN → glimmer-open-gsq**. На второй ПК уходит контекст чата.
- Для консультаций оставьте основной моделью NeoHorse или Kilo. В меню **Рой → LAN** отметьте модели. Каждый удалённый участник получит только текущий вопрос и инструкции роли. При выборе Kilo ответы помощников войдут в запрос к Kilo.
- Когда основная модель находится в LAN, можно выбрать **Рой → На ПК**. Ответы локальных помощников получит LAN. В автономном и приватном режимах сетевые помощники недоступны.

Для этой модели чат и помощники используют [настройки Meta](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF#best-practices) `temperature=1.0`, `top_p=0.95`, `top_k=64`. В меню модели выберите глубину рассуждений для чата — `low`, `medium`, `high` или `xhigh` (по умолчанию). Если LAN ведёт рой, её помощники используют этот же уровень. При другой основной модели помощники LAN используют `xhigh`. Уровень задаёт режим рассуждения, точное число токенов выбирает модель.

## Файлы на этом ПК

1. Создайте папку `C:\AI\MODELS`. Все пути ниже начинаются в ней.
2. Сверьте названия и папки с [перечнем файлов и их SHA-256](aio-gpt.sha256). В каждой группе с поиском по маске оставьте один вариант модели. Для видео, звуков и музыки нужен [FFmpeg](https://ffmpeg.org/download.html) с libx264, AAC и libmp3lame в `C:\Windows\ffmpeg.exe`.
3. Перезапустите приложение. Проверьте нужную команду из [руководства](../README.md). Каталог доступен в мастере и в настройках моделей под заголовком «Движки».

Ссылки **на исходники** ведут к модели до локальной конвертации или к другой конфигурации весов. Простое переименование не меняет формат. Для полного совпадения нужны указанные файлы из готового комплекта. Отдельные авторы требуют авторизации, принятия условий или ограничивают коммерческое использование. Лицензия приложения не распространяется на веса.

## NeoHorse Precision

Основная модель для RX 580 2048SP использует [веса и проектор Q8](https://huggingface.co/TalasCloud/NeoHorse-1-9B-Heretic-Polaris-Precision-GGUF). [Установка и привязка к существующим чатам](../scripts/polaris/README.md#профиль-neohorse-для-rx-580-2048sp) требуют патчей llama.cpp Polaris. Windows запрашивает прямое чтение модели, проектора и весов диффузии с резервным буферизованным чтением. Для новой установки поместите `NeoHorse_Precision.gguf` и `Qwen3.5-9B.mmproj-Q8_0.gguf` в папку `text`. Для старых установок сохраняется поддержка файла выбора.

Команда `python -B scripts/check-aio.py --sha256` проверяет файлы Precision, привязку к ID чата и общие модели мультимедиа. Для архивного комплекта MiniCPM5 с адаптерами укажите `--profile minicpm5`. Для полного каталога, включая альтернативы RDNA2, укажите `--profile all`.

## MiniCPM5

В `text` поместите [FIT-IQ3_XXS.gguf](https://huggingface.co/SC117/MiniCPM5-15B-A2.5B-abliterated-FIT-GGUF).
Используйте исходные имена файлов из [списка SHA-256](aio-gpt.sha256).
В `text/MiniCPM5-Polaris` можно добавить [DSpark adapt-130560](https://huggingface.co/oneiron-dev/MiniCPM5-15B-A2.5B-DSpark-GGUF)
с полным словарём и [адаптер T2 12–18](https://huggingface.co/punalmanalan/MiniCPM5-15B-A2.5B-Jetson-Looped-Adapters).
У этого текстового GGUF нет проектора для зрения.

[Параметры OpenBMB](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B) для обычного чата —
temperature 0,7, top_p 0,8, top_k 20, presence penalty 1,5. С рассуждением —
1,0, 0,95, 0 и 0 соответственно. В обоих режимах min_p 0, repeat penalty 1.

## E5 · Laya

Оба помощника работают на ЦП. При включённом автозапуске локального сервера Неко подготавливает их в фоне. Большие модели загружаются по запросу.

- В `embeddings/multilingual-e5-small` сохраните [веса E5 UINT8](https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model_uint8.onnx) под именем `model_int8.onnx` и [tokenizer.json](https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx/tokenizer.json). Размер вектора равен 384.
- Из [релиза Laya](https://github.com/nekko-labs/nekko-agent/releases/tag/decision-models-v1) скачайте пять файлов с префиксом `laya-multilingual.` в `decision/laya-multilingual`. Уберите префикс. Нужны `model_fp16.onnx`, `config.json`, `rl_agent_config.json`, `tokenizer_config.json` и `tokenizer.json`. См. [принятие решений](decision-models.md).

## MOSS

Поместите `Juggernaut-MOSS-Turbo-v2-Q8_0-LSQ.gguf` в `images`. LSQ означает подбор масштаба каждого блока Q8_0 методом наименьших квадратов по весам. Калибровка по активациям не применялась. Иной GGUF с тем же именем не пройдёт проверку SHA-256. Сборка не скачивает и не заменяет веса. Если осталась только Qizhen, её можно по-прежнему выбрать в режиме фото.

Для точной замены фона скачайте [MODNet FP32 для ONNX](https://huggingface.co/Xenova/modnet/resolve/fa2fa546052fba4c08921230a26cc69a333fca12/onnx/model.onnx) (Apache-2.0). Сохраните как `detailers/matting/modnet.onnx`. Приложите портрет, затем пейзаж. Напишите «Объедини фото. Человек с первого, фон со второго». Этот режим обходит диффузию, оставляет лицо и одежду с исходного снимка и подгоняет второй снимок под размеры первого. Если маску построить нельзя, приложение сообщит об этом.

Поместите [tokenizer.json](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT/resolve/main/tokenizer/tokenizer.json) в `images` рядом с GGUF. Сверьте хеш с манифестом.

Для портретов и фотографий есть необязательная пара LoRA. Возьмите [Realism Enhancer v1](https://civitai.com/models/3023438?modelVersionId=3433342) и [Ultra Real MOSS V3](https://civitai.com/models/2462105?modelVersionId=3478360). Сохраните файлы в `loras` под точными именами из [манифеста](aio-gpt.sha256). Карточки найдены по SHA-256. [Afterlight v1](https://civitai.com/models/3016917?modelVersionId=3424873) оставлен для сравнения, автоматически не включается. Проверьте условия использования каждой модели.

| Папка | Что искать | Источник |
| --- | --- | --- |
| `images` | Juggernaut MOSS Turbo v2 | `Juggernaut-MOSS-Turbo-v2-Q8_0-LSQ.gguf` из локального комплекта. Веса в релиз не входят. |
| `text` | Qwen3.5 9B Heretic 2.1 MOSS TE Q8_0 ACTCAL | [Семейство MOSS](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT) |
| `vae` | Flux2 VAE FP32 | [Исходник MOSS VAE](https://huggingface.co/realrebelai/MOSS-Image_GGUFs/tree/main) |
| `detailers/faces` | Три ONNX для поиска лиц, проверки сходства и восстановления | [YuNet 2023mar](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), [SFace 2021dec](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), [GPEN BFR 512](https://github.com/facefusion/facefusion-assets/releases/download/models-3.0.0/gpen_bfr_512.onnx) |
| `detailers/restoration` | 1× GaterV3 Restore FP32 ONNX | [Phhofm](https://github.com/Phhofm/models/releases/tag/1xgaterv3_r_restore), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `upscalers` | ClearReality V1 Normal FP32 ONNX | [Kim2091](https://huggingface.co/Kim2091/ClearRealityV1) |

Обе версии ACTCAL и локальные экспорты ONNX сверяйте по хешам. Публичные ссылки на идентичные варианты ACTCAL не подтверждены. Для улучшения готовых фото требуются три последние строки.

## Wan 2.2

Для финальной обработки нужны также модели лиц, GaterV3 и ClearReality из раздела MOSS.

- `video` · [Wan 2.2 TI2V 5B Turbo GGUF](https://huggingface.co/hum-ma/Wan2.2-TI2V-5B-Turbo-GGUF/tree/main). В комплекте используется местная смешанная квантизация GSQ-RCO.
- `text` · [UMT5 XXL GGUF](https://huggingface.co/city96/umt5-xxl-encoder-gguf/tree/main). Смешанная квантизация из перечня отличается.
- `loras` · необязательная [DR34ML4Y TI2V 5B V1](https://civitai.com/models/1811313?modelVersionId=2099309), вес 1,0.
- `vae` · [Wan 2.2 VAE](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/5df3a4a3ed0628002308022198249dbbbd045d09/split_files/vae/wan2.2_vae.safetensors) для входного изображения.
- `vae/lightvae-pro-stream-FP32-ONNX-original-2026-11-17` · [LightVAE Pro](https://huggingface.co/lightx2v/LightVAE/tree/4925ea978147b9de492d7a5fd4f9c6d1854ca1cc). Нужен локальный потоковый экспорт с файлами `start.onnx`, `step.onnx` и общей `weights.bin`. Исходная контрольная точка сама по себе не запускается.
- `detailers/interpolation` · [RIFE v4.6](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029). Сохраните файлы flownet.param и flownet.bin вместе в подпапке из перечня.
- `detailers/lipsync` · [Wav2Lip GAN 96](https://github.com/facefusion/facefusion-assets/releases/download/models-3.0.0/wav2lip_gan_96.onnx) для синхронизации речи. Проверьте [ограничения автора](https://github.com/Rudrabha/Wav2Lip) до использования.

## ACE-Step

- Для музыки до 5 минут и русского вокала достаточно [ACE-Step 1.5 Turbo Q8_0 для audio.cpp](https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/b0cc520b36ebcf0434a97184224a670677379895/ACE-Step1.5-GGUF/turbo/ace-step-1.5-turbo-q8_0.gguf). Положите файл в `music/ace-step-1.5/turbo`. Для автоматической проверки слов установите Whisper.

## Tiny Vanya · TinyASR · SA3

- Диктовка и разговор · из корня репозитория запустите `python -B scripts/install-tinyasr.py`. Скрипт скачает [TinyASR, TinyLID и Silero VAD](https://huggingface.co/TelegramMessenger/TinyASR/tree/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239/models), сверит SHA-256 архивов и распакованных файлов, затем сохранит их в `audio/stt/tinyasr`. Нужны три файла — en-ru-uk.tzf, tinylid.bin и silero_vad.onnx. Оба языка распознаются на ЦП. Включите «Авто» для повтора онлайн при ошибке или «Только на ПК», чтобы не отправлять аудио.
- Отдельная проверка русского пения · [Whisper large v3 turbo Q8_0](https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin) в `audio/stt`.
- [Tiny Vanya F1](https://huggingface.co/region23/tiny-vanya) озвучивает сообщения, голосовые ответы и видео на CPU. Файлы находятся в `audio/tts/tiny-vanya`. Веса, словарь и зависимости устанавливаются отдельно. Прочтите [Dialogs OpenRAIL](https://huggingface.co/region23/tiny-vanya/blob/4c2bd5ccae1fd397c192d4bcb2d9962a2c6acc20/LICENSE-Dialogs-OpenRAIL.md), включая ограничения раздела 2. Если согласны, установите Git, Python 3.11+ и uv. Из папки установленной версии запустите `python -B scripts/install-tiny-vanya.py --accept-openrail`. Нужен интернет для загрузки. Для местного синтеза интернет не требуется. В разделе «Голос и аудио» можно прослушать голос и настроить скорость, выразительность и высоту. По умолчанию они равны 1,2×, 1× и примерно −3 полутонам. Настройки действуют для чтения и голосовых ответов. В студии параметры задаёт план ролика.
- Эффекты · в `audio/sfx` нужны [SA3 Small SFX DiT](https://huggingface.co/thepatch/stable-audio-3-small-sfx-GGUF/resolve/fcbd756cde8f9cc4d0213433d868063593d6ca22/stable-audio-3-small-sfx-dit-0.5B-v1.0-Q8_0.gguf), [SAME](https://huggingface.co/thepatch/stable-audio-3-small-sfx-GGUF/resolve/fcbd756cde8f9cc4d0213433d868063593d6ca22/stable-audio-3-small-sfx-same-s-v1.0-Q8_0.gguf), [conditioner](https://huggingface.co/thepatch/stable-audio-3-small-sfx-GGUF/resolve/fcbd756cde8f9cc4d0213433d868063593d6ca22/stable-audio-3-small-sfx-conditioner-v1.0-F32.gguf), [T5Gemma encoder](https://huggingface.co/thepatch/t5gemma-b-b-ul2-GGUF/resolve/26caadf5cb1b6523370caff61f6a32337f46625e/t5gemma-b-b-ul2-encoder-0.3B-v1.0-F16.gguf) и [vocab](https://huggingface.co/thepatch/t5gemma-b-b-ul2-GGUF/resolve/26caadf5cb1b6523370caff61f6a32337f46625e/t5gemma-b-b-ul2-v1.0-vocab.gguf). Для DiT и SAME приведены исходники Q8 до локальной GSQ-RCO.

## Проверка комплекта

Из исходников этой версии с Python 3.11 или новее запустите `python -B scripts/check-aio.py`. Добавьте `--sha256` для проверки содержимого. Программа читает только перечисленные файлы на этом ПК. Пропуски необязательных моделей допустимы для частичной установки. Проверка не устанавливает программы и не проверяет окружение Tiny Vanya.
