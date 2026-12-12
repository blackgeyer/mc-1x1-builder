# EN: mc-texturepack-creator

**Author / Author:** blackgeyer | **License / License:** MIT | **Contact / Contact:** blackgeyer@tuta.io

An open-source tool for building and maintaining Minecraft texture packs. It works as an interactive text menu and as a non-interactive batch builder.

**Status:** early version. The code has not been verified on every platform and every Minecraft version yet. Start with one project and one version, and check the result in the game.

## Features

* **Automatic sources:** Default projects download the official `client.jar` from Mojang's servers. The SHA-1 checksum is verified and the file is cached.
* **Custom sources:** Use a `.zip`, `.jar`, `.tar.gz` or a folder on disk. For custom materials, the tool reads the `LICENSE.txt` inside and warns you if your license conflicts with it.
* **Projects:** Each project lives in `my_projects/<name>/`. You can extract a pack, replace individual textures, archive the project, change its settings or delete it.
* **Texture compression:** Shrink every texture to an N×N square (box, bilinear, bicubic, lanczos or nearest), or keep the original sizes. Exceptions keep chosen files or folders untouched.
* **Generated files:** `pack.mcmeta`, `LICENSE.txt` and `README.md` are created from templates or your own text. You can also add `pack.png` (or an SVG for reference) and extra files.
* **pack_format:** Read from the `client.jar` when present. Otherwise taken from a table in `data/pack_formats.json`, which you can rebuild from all release jars in Settings.
* **Archive formats:** zip (optional AES password via `pyzipper`), tar.gz, and rar (uses the external `rar` tool).
* **Texture catalogs:** Reusable sets of textures, empty or built from a blacklist or whitelist of a material, used to replace textures in projects.
* **Automatic mode (`-s`):** Builds projects without prompts. Options can come from `config/auto.json` or from command-line flags. Supports several Minecraft versions in one run, a size override, archive format, password from an environment variable, a dry run, and a JSON report.
* **Localization:** All interface text is in `locales/en_US.yml`. Set `locale_dir` and `locale` in Settings to use your own translation.
* **Settings without hardcode:** Defaults are in `config/defaults.json`. Changes made in the menu are saved to `config/settings.json`, and only the changed values are stored there.
* **Safe file handling:** Damaged JSON files are copied aside (`*.broken-<time>`) and the defaults are used. Missing folders are created, and file system errors are shown as messages, not crashes.
* **Help everywhere:** Type `?` at any prompt to open a help window. Type `<` to go back.

## Installation & Running (`installation.txt`)

Requires Python 3.10 or newer and an internet connection. RAR support needs the `rar` command-line tool.

* **Windows:** Extract the project folder and double-click `start.bat`. The script creates `venv\`, installs the requirements and opens the menu. For automatic mode: `start.bat -s`.
* **Linux & macOS:** Install Python 3.10+ with `venv` (for example `sudo apt install python3 python3-venv`, or `brew install python` on macOS). Go to the project folder, run `chmod +x start.sh` once, then `./start.sh`. For automatic mode: `./start.sh -s`.
* **Outputs:** Built packs go to `my_projects/<name>/build/`. Archived projects go to `archives/`. Logs go to `reports/`.
* **Configuration:** Defaults are in `config/defaults.json`. Use the Settings menu to change them. Hand editing `settings.json` is possible but not necessary.

### Automatic mode examples

```bash
./start.sh -s --dry-run                                   # show the plan, build nothing
./start.sh -s -p mypack -v 1.20.1,1.21.4,26.3 --size 8    # three versions, compressed to 8x8
./start.sh -s -p mypack --no-compress --archive tar.gz    # no compression, tar.gz
MCTC_PASS='secret' ./start.sh -s -p mypack --password-env MCTC_PASS
```

Exit codes: `0` all builds succeeded (skipped license conflicts are not errors), `1` at least one build failed or nothing was found, `2` configuration error.

## Known issues

* Packs for some Minecraft versions may show a "incompatible pack" warning or have unreadable GUI elements, because GUI textures are often reduced. Check the result in the game for each version you publish.
* If a version has no `pack_format` in its jar and no entry in the table, the value 0 is written and a warning is shown. Use Settings → Rebuild pack_format table to fill the table.
* tar.gz cannot be password protected. Use zip or rar for that.
* rar passes the password as a command-line argument to the external tool, so it may be visible to other processes while the tool runs.
* The Mojang manifest is loaded again for each version in automatic mode. This is slower than necessary.

## Legal note

Default projects include unmodified Mojang assets (for example entity and font textures) and downscaled versions of other Mojang textures. The MIT license covers this project's code and original text only. Mojang assets are governed by the [Minecraft EULA](https://www.minecraft.net/eula) and [Mojang's usage guidelines](https://www.minecraft.net/usage-guidelines). This project is not affiliated with or endorsed by Mojang Studios or Microsoft.

---

# RU: mc-texturepack-creator

**Автор / Author:** blackgeyer | **Лицензия / License:** MIT | **Контакт / Contact:** blackgeyer@tuta.io

Инструмент с открытым исходным кодом для создания и поддержки текстурпаков Minecraft. Работает как интерактивное текстовое меню и как пакетный сборщик без вопросов.

**Статус:** ранняя версия. Код ещё не проверен на всех платформах и во всех версиях Minecraft. Начните с одного проекта и одной версии и проверьте результат в игре.

## Возможности

* **Автоматические исходники:** Проекты Default загружают официальный `client.jar` с серверов Mojang. Контрольная сумма SHA-1 проверяется, файл кешируется.
* **Свои исходники:** Используйте `.zip`, `.jar`, `.tar.gz` или папку на диске. Для своих материалов программа читает `LICENSE.txt` внутри и предупреждает, если ваша лицензия с ним несовместима.
* **Проекты:** Каждый проект хранится в `my_projects/<имя>/`. Можно извлечь пак, заменить отдельные текстуры, архивировать проект, изменить настройки или удалить его.
* **Сжатие текстур:** Уменьшение всех текстур до квадрата N×N (box, bilinear, bicubic, lanczos или nearest) или сохранение исходных размеров. Исключения оставляют выбранные файлы и папки без изменений.
* **Генерируемые файлы:** `pack.mcmeta`, `LICENSE.txt` и `README.md` создаются по шаблонам или из вашего текста. Можно добавить `pack.png` (SVG копируется для справки) и дополнительные файлы.
* **pack_format:** Берётся из `client.jar`, если он там есть. Иначе из таблицы `data/pack_formats.json`, которую можно пересобрать из всех релизных jar в настройках.
* **Форматы архивов:** zip (необязательный пароль AES через `pyzipper`), tar.gz и rar (использует внешнюю программу `rar`).
* **Каталоги текстур:** Наборы текстур для замены в проектах: пустой каталог или blacklist/whitelist по текстурам материала.
* **Автоматический режим (`-s`):** Собирает проекты без вопросов. Параметры берутся из `config/auto.json` или из флагов командной строки. Поддерживаются несколько версий Minecraft за один запуск, переопределение размера, формат архива, пароль из переменной окружения, сухой запуск и JSON-отчёт.
* **Локализация:** Все тексты интерфейса находятся в `locales/en_US.yml`. В настройках можно указать `locale_dir` и `locale` и подключить свой перевод.
* **Настройки без хардкода:** Значения по умолчанию лежат в `config/defaults.json`. Изменения из меню сохраняются в `config/settings.json`, и в него попадают только изменённые значения.
* **Безопасная работа с файлами:** Повреждённые JSON-файлы копируются в сторону (`*.broken-<время>`), используются значения по умолчанию. Недостающие папки создаются, ошибки файловой системы показываются сообщением, а не аварийным завершением.
* **Справка везде:** В любом вопросе введите `?`, чтобы открыть окно справки. Введите `<`, чтобы вернуться назад.

## Установка и запуск (`installation.txt`)

Требуются Python 3.10 или новее и подключение к интернету. Для RAR нужна консольная программа `rar`.

* **Windows:** Распакуйте папку проекта и дважды нажмите `start.bat`. Скрипт создаст `venv\`, установит зависимости и откроет меню. Автоматический режим: `start.bat -s`.
* **Linux и macOS:** Установите Python 3.10+ с модулем `venv` (например, `sudo apt install python3 python3-venv` или `brew install python` на macOS). Перейдите в папку проекта, один раз выполните `chmod +x start.sh`, затем `./start.sh`. Автоматический режим: `./start.sh -s`.
* **Результаты:** Собранные паки лежат в `my_projects/<имя>/build/`. Архивированные проекты — в `archives/`. Логи — в `reports/`.
* **Настройка:** Значения по умолчанию в `config/defaults.json`. Меняйте их через меню Settings. Ручное редактирование `settings.json` возможно, но не обязательно.

### Примеры автоматического режима

```bash
./start.sh -s --dry-run                                   # показать план, ничего не собирать
./start.sh -s -p mypack -v 1.20.1,1.21.4,26.3 --size 8    # три версии, сжатие до 8x8
./start.sh -s -p mypack --no-compress --archive tar.gz    # без сжатия, tar.gz
MCTC_PASS='secret' ./start.sh -s -p mypack --password-env MCTC_PASS
```

Коды возврата: `0` все сборки успешны (пропущенные из-за конфликта лицензии не считаются ошибкой), `1` есть ошибки или нечего собирать, `2` ошибка настроек.

## Известные проблемы

* Паки для некоторых версий Minecraft могут показывать предупреждение о несовместимости или содержать нечитаемые элементы интерфейса, так как GUI-текстуры часто уменьшаются. Проверяйте результат в игре для каждой версии, которую публикуете.
* Если у версии нет `pack_format` в jar и записи в таблице, записывается значение 0 и показывается предупреждение. Заполните таблицу через Settings → Rebuild pack_format table.
* tar.gz нельзя защитить паролем. Для этого используйте zip или rar.
* rar передаёт пароль внешней программе аргументом командной строки, поэтому он может быть виден другим процессам во время работы.
* В автоматическом режиме манифест Mojang загружается заново для каждой версии. Это медленнее, чем могло бы быть.

## Правовое примечание

Проекты Default содержат нетронутые ассеты Mojang (например, текстуры сущностей и шрифтов) и уменьшенные версии остальных текстур Mojang. Лицензия MIT распространяется только на код проекта и авторский текст. Ассеты Mojang регулируются [EULA Minecraft](https://www.minecraft.net/eula) и [правилами использования ассетов Mojang](https://www.minecraft.net/usage-guidelines). Проект не связан с Mojang Studios и Microsoft и не одобрен ими.
