## Персональный Telegram-бот-агрегатор каналов с гибкой фильтрацией

### 1. Архитектура

**Компоненты:**

1. **Хранилище каналов и правил**

   * Таблица `channels`: `id, name, type, active`

     * type: `discounts`, `articles`, `deals`, `news`
   * Таблица `filters`: `channel_id, type, keyword, enabled`

     * Настройка, что вытаскивать с каждого канала (Amazon, статьи по Python и т.д.)

2. **Сбор сообщений**

   * Использовать `Telethon` или `Pyrogram`
   * Периодическая проверка новых сообщений всех активных каналов
   * Сохранять в таблицу `messages` с отметкой, что еще не отправлено пользователю

3. **Telegram-бот для управления и дайджеста**

   * Бот принимает команды пользователя и выводит дайджест или управляет каналами

---

### 2. База данных

**Таблица `channels`**

```
id | name          | type      | active
1  | Скидки Amazon | discounts | 1
2  | IT статьи     | articles  | 1
```

**Таблица `filters`**

```
id | channel_id | type     | keyword   | enabled
1  | 1          | domain   | amazon    | 1
2  | 2          | keyword  | Python    | 1
```

**Таблица `messages`**

```
id | channel_id | text | url | timestamp | sent_to_user
```

---

### 3. Команды Telegram-бота

| Команда                                       | Действие                                                                 | Пример ответа                                            |
| --------------------------------------------- | ------------------------------------------------------------------------ | -------------------------------------------------------- |
| `/discount`                                   | Выводит новые сообщения категории discounts с момента последнего запроса | `1. Amazon SSD 1TB — $89.99\n2. Wi-Fi 6 роутер — $59.99` |
| `/channels`                                   | Список всех каналов с их типами                                          | `1. Скидки Amazon (discounts)\n2. IT статьи (articles)`  |
| `/add <channel_name> <type>`                  | Добавляет новый канал                                                    | `Channel "My Deals" added with type "discounts"`         |
| `/remove <channel_name>`                      | Деактивирует канал                                                       | `Channel "IT статьи" removed`                            |
| `/add_filter <channel_name> <type> <keyword>` | Добавляет фильтр                                                         | `Filter "amazon" added to channel "Скидки Amazon"`       |
| `/remove_filter <channel_name> <keyword>`     | Убирает фильтр                                                           | `Filter "amazon" removed from channel "Скидки Amazon"`   |

---

### 4. Логика команд (пример Python)

```python
@bot.message_handler(commands=['discount'])
def send_discounts(message):
    new_messages = get_new_messages(category='discounts', last_check=message.from_user.id)
    if not new_messages:
        bot.reply_to(message, "Новых скидок нет.")
        return
    response = "\n".join(f"{i+1}. {m['text']} — {m['url']}" for i, m in enumerate(new_messages))
    bot.reply_to(message, response)
    mark_messages_sent(new_messages, user_id=message.from_user.id)

@bot.message_handler(commands=['add'])
def add_channel_command(message):
    add_channel(name, type_)
    bot.reply_to(message, f'Channel "{name}" added with type "{type_}"')

@bot.message_handler(commands=['remove'])
def remove_channel_command(message):
    remove_channel(name)
    bot.reply_to(message, f'Channel "{name}" removed')

@bot.message_handler(commands=['channels'])
def list_channels_command(message):
    channels = list_channels()
    bot.reply_to(message, "\n".join(f"{c['name']} ({c['type']})" for c in channels))
```

---

### 5. Улучшения и расширения

* Отслеживание повторяющихся тем/товаров в нескольких каналах
* Уведомления по приоритету (например, скидка > X%)
* Использование AI/embeddings для фильтрации «интересного именно мне» без ручного списка ключевых слов
* Возможность создавать дополнительные команды для других категорий, например `/articles`, `/news`
