from http.server import BaseHTTPRequestHandler, HTTPServer
import json, time

count = 0
ERR = json.dumps(
    {
        "error": {
            "message": "Rate limit reached for model `llama-3.3-70b-versatile` in organization `org_x` service tier `on_demand` on tokens per day (TPD): Limit 100000, Used 99900, Requested 1200. Please try again in 10s. Need more tokens?",
            "type": "tokens",
            "code": "rate_limit_exceeded",
        }
    }
).encode()
OK = json.dumps(
    {
        "id": "chatcmpl-fake",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": "fake",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": "{}"},
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
    }
).encode()


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        global count
        self.rfile.read(int(self.headers.get("content-length", 0)))
        count += 1
        if count == 1:
            self.send_response(429)
            self.send_header("retry-after", "10")
            body = ERR
        else:
            self.send_response(200)
            body = OK
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)
        print(f"request #{count} -> {'429' if count == 1 else '200'}", flush=True)


HTTPServer(("0.0.0.0", 9999), H).serve_forever()
