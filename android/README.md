# Android Smart Pantry

Адрес API задаётся при сборке. Все команды выполняются в C:\Users\korobochka_sahara\projects\paper\android

## Эмулятор

По умолчанию используется `http://10.0.2.2:8000/`:

```powershell
.\gradlew.bat assembleDebug
```

Эмулятор обращается к локальному API компьютера через специальный адрес 10.0.2.2. Запустите backend на порту 8000. APK сохраняется в app/build/outputs/apk/debug/app-debug.apk.

## OCR

По умолчанию используется настоящий сервер OCR. Чтобы собрать и установить демо-версию на запущенный эмулятор, выполните из каталога `android`:

```powershell
.\gradlew.bat :app:installDebug '-PpantryOcrMock=true'
```

`assembleDebug` только создаёт APK. Если используете эту команду, установите полученный APK вручную. После `installDebug` откройте приложение с устройства. Запуск кнопкой Run в Android Studio может пересобрать приложение с настройками IDE. Чтобы включить деморежим и для сборок из IDE, добавьте `pantryOcrMock=true` в `android/gradle.properties` и запустите сборку снова.

На экране запасов появится надпись «Демо-режим OCR». Приложение подставит молоко, хлеб и яйца и поищет совпадения в каталоге. Для поиска кандидатов нужен доступный бэкенд. Запрос к OCR не отправляется.

## Проверка

```powershell
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest
```

`ApiContractTest` проверяет Enum единиц/категорий, чтение дробных количеств как JSON-строк и чисел и передачу ожидаемого остатка при ручном редактировании.
