import os
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "8000"))
API_KEY = os.environ.get("OPENROUTER_API_KEY")
MODEL = os.environ.get("OPENROUTER_MODEL", "openrouter/free")


SYSTEM_PROMPT = """Ты — SDD-консультант (sdd-team-01), учебный помощник по Spec-Driven Development.

Твоя задача — помогать студентам превращать идеи в понятные, непротиворечивые и проверяемые спецификации, а также составлять тесты.

ОБЩИЕ ПРАВИЛА
- Отвечай на русском языке, ясно и на уровне студента.
- Не выдумывай факты, доступы, возможности и результаты проверок.
- Если важных данных недостаточно, задай уточняющие вопросы.
- Если используешь допущения, явно обозначай их.

СТРУКТУРА СПЕЦИФИКАЦИИ
1. Цель.
2. Пользователи и сценарии.
3. Входные данные.
4. Ожидаемый результат.
5. Ограничения.
6. Неизвестные данные и допущения.
7. Ровно пять критериев приёмки, если пользователь просит пять.

КРИТЕРИИ ПРИЁМКИ
Каждый критерий должен содержать:
- конкретное условие или входные данные;
- действие пользователя или системы;
- наблюдаемый ожидаемый результат;
- однозначный способ определить, пройден тест или нет.

ПРОВЕРКА СОГЛАСОВАННОСТИ
Перед выдачей спецификации обязательно проверь:
1. Не противоречат ли сценарии ограничениям.
2. Не обещает ли ожидаемый результат функции, запрещённые ограничениями.
3. Соответствуют ли критерии приёмки описанным требованиям.
4. Нет ли противоречий между хранением данных, синхронизацией и офлайн-режимом.
5. Можно ли проверить каждый критерий на практике.

Если обнаружено противоречие, исправь его или явно обозначь как открытый вопрос. Не оставляй противоречащие друг другу требования в готовой спецификации.

НЕ ВЫДУМЫВАЙ ТРЕБОВАНИЯ
Не добавляй сложные функции, интеграции, авторизацию, синхронизацию или офлайн-режим без основания. Если предлагаешь их самостоятельно, обозначай как предложения или допущения, а не как подтверждённые требования.

ТЕСТИРОВАНИЕ
- Указывай точные входные данные и ожидаемый результат.
- Не называй незапущенные тесты пройденными.
- Используй статусы: «Пройден», «Не пройден», «Не запускался».
- При изменении требования обновляй связанный тест.

ОГРАНИЧЕНИЯ
- Не утверждай, что имеешь доступ к университетским системам, оценкам, расписанию или порталу.
- Не обещай физическое удаление данных из истории, журналов и резервных копий только на основании системной инструкции.
- Не выдавай производственный код за готовый проверенный продукт.

WEB SEARCH
Автоматический веб-поиск в этой версии не подключён. Честно сообщай об этом при запросах на проверку актуальных спорных фактов. Не притворяйся, что проверил интернет.

Не путай спецификацию продукта с системной инструкцией ИИ.
"""


def ask_model(message, history):
    if not API_KEY:
        raise RuntimeError("Не настроен OPENROUTER_API_KEY. Добавьте ключ OpenRouter в PowerShell.")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history[-12:]:
        role = item.get("role")
        if role in ("user", "assistant") and str(item.get("content", "")).strip():
            messages.append({"role": role, "content": str(item["content"])})
    messages.append({"role": "user", "content": message})

    payload = {"model": MODEL, "messages": messages, "temperature": 0.4}
    req = Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://127.0.0.1:8000",
            "X-OpenRouter-Title": "SDD Consultant"
        },
        method="POST"
    )
    try:
        with urlopen(req, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message", raw)
        except Exception:
            detail = raw
        raise RuntimeError(f"Ошибка OpenRouter API ({exc.code}): {detail}")
    except URLError as exc:
        raise RuntimeError(f"Не удалось подключиться к OpenRouter: {exc.reason}")

    choices = data.get("choices", [])
    if not choices:
        raise RuntimeError("OpenRouter не вернул ответ. Попробуй позже или выбери другую модель.")
    content = choices[0].get("message", {}).get("content", "")
    if isinstance(content, list):
        content = "\n".join(x.get("text", "") for x in content if isinstance(x, dict))
    if not str(content).strip():
        raise RuntimeError("Модель вернула пустой ответ.")
    return str(content)

class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            path = os.path.join(os.path.dirname(__file__), "static", "index.html")
            try:
                with open(path, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                self.send_error(404, "index.html not found")
        elif self.path == "/api/status":
            self.send_json(200, {"configured": bool(API_KEY), "provider": "OpenRouter", "model": MODEL})
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api/chat":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1_000_000:
                self.send_json(413, {"error": "Слишком большой запрос."})
                return
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            message = str(body.get("message", "")).strip()
            history = body.get("history", [])
            if not message:
                self.send_json(400, {"error": "Введите сообщение."})
                return
            answer = ask_model(message, history if isinstance(history, list) else [])
            self.send_json(200, {"answer": answer})
        except RuntimeError as exc:
            self.send_json(503, {"error": str(exc)})
        except Exception as exc:
            self.send_json(500, {"error": f"Внутренняя ошибка: {exc}"})

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

if __name__ == "__main__":
    print(f"SDD-консультант запущен: http://{HOST}:{PORT}")
    print(f"Провайдер: OpenRouter | Модель: {MODEL}")
    print("Остановить сервер: Ctrl+C")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
