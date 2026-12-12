> **Author / Автор:** blackgeyer | **License / Лицензия:** MIT | **Contact / Контакт:** blackgaier2000@gmail.com

# EN: mc-texturepack-creator

An open-source development environment for creating texture packs and textures for Minecraft — free and with no manual work required.

Features:

* **Fully automatic:** No need to manually download source texture assets from sketchy websites; the script fetches the required assets directly from Mojang's servers and verifies their checksums afterward.
* **No-hardcode:** Highly customizable — you can configure automatic license file generation, custom `icon.png`/`svg` insertion directly in the config file etc.

## Installation & Running (`installation.txt`)

Requires Python 3.10 or newer and an internet connection.

* **Windows:** Extract the project folder, double-click `prepare.bat` to set up the virtual environment and install dependencies from `requirements.txt`, then run `python build_packs.py` (or `python3 build_packs.py`). Archives appear in `output\`, and logs are saved in `reports\`.
* **Linux & macOS:** Install Python 3.10+ and `venv` (or `brew install python` on macOS), navigate to the project folder, run `source prepare.sh` (after `chmod +x prepare.sh` if needed), then run `python build_packs.py`. Archives are placed in `output/`, and logs in `reports/`.
* **Configuration & Logs:** Adjust settings in `config.yml`. Each run writes a `reports/report_<date_time>.log` file containing a summary table and warnings.



## Issues:

This version of the script cannot automatically assign the exact `pack_format` for the corresponding Minecraft version yet, though in most cases you can safely ignore the client's incompatible `pack_format` warning.

---

# RU: mc-texturepack-creator

Среда разработки с открытым исходным кодом для создания текстурпаков и текстур для Minecraft — бесплатно и без ручной работы.

Возможности:

* **Полная автоматизация:** Не нужно вручную скачивать исходные текстуры с сомнительных сайтов — скрипт загружает нужные файлы напрямую с серверов Mojang и проверяет их контрольные суммы.
* **Без хардкода:** Гибкая настройка — можно задать автоматическую генерацию файла лицензии, вставку кастомного `icon.png`/`svg` прямо в конфиге и многое другое.

## Установка и запуск (`installation.txt`)

Требуются Python 3.10 или новее и подключение к интернету.

* **Windows:** Распакуйте папку проекта, дважды нажмите `prepare.bat` для создания виртуального окружения и установки зависимостей из `requirements.txt`, затем запустите `python build_packs.py` (или `python3 build_packs.py`). Готовые архивы появятся в папке `output\`, а отчёты — в `reports\`.
* **Linux и macOS:** Установите Python 3.10+ и `venv` (или `brew install python` на macOS), перейдите в папку проекта, выполните `source prepare.sh` (предварительно сделав файл исполняемым через `chmod +x prepare.sh`, если нужно), затем запустите `python build_packs.py`. Архивы сохраняются в `output/`, а отчёты — в `reports/`.
* **Настройка и отчёты:** Параметры меняются в файле `config.yml`. После каждого запуска создаётся лог `reports/report_<date_time>.log` со сводной таблицей и списком предупреждений.



## Проблемы:

Эта версия скрипта пока не умеет автоматически назначать точный `pack_format` для соответствующей версии Minecraft, однако в большинстве случаев предупреждение клиента о несовместимом `pack_format` можно безопасно игнорировать.
