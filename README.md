# Redmine Auto Time MVP

MVP-приложение на Flask для входа пользователей, принудительной смены пароля при первом входе и базовой admin-панели.

## Быстрый старт

1. Создайте виртуальное окружение:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

1. Установите зависимости:

```bash
pip install -r requirements.txt
```

1. Инициализируйте БД:

```bash
flask --app run.py init-db
```

1. Создайте первого администратора:

```bash
flask --app run.py seed-admin --login admin --password AdminPass123
```

1. Запустите приложение:

```bash
flask --app run.py run --debug
```

## Реализованные модули

- `auth`: вход, выход, принудительная смена пароля.
- `admin`: список пользователей, создание пользователя, карточка пользователя, сброс пароля.
- `main`: защищенная рабочая страница.

