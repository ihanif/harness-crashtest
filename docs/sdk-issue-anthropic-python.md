# Issue for anthropics/anthropic-sdk-python (public; not a security issue)

Title: `get_final_message()` returns an empty message and raises no error when the stream stops after `message_start`

Body:

Sometimes the connection drops after `message_start` and before `message_stop`. Then `MessageStream.get_final_message()` returns a `Message` with `content=[]` and `stop_reason=None`. It raises no exception. In the same case, the TypeScript SDK raises an error (`AnthropicError: stream ended without producing a Message with role=assistant`).

An agent loop that does not check `stop_reason` takes this message as a complete, empty answer. The loop then ends the task as a success. I found this problem when I crash-tested agent harnesses against a fake server. A tutorial-style loop accepted the cut stream as its final answer.

Repro (anthropic 2.12.0, Python 3.13.2). It needs no network access:

```python
import anthropic, json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("connection", "close")
        self.end_headers()
        msg = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": [],
               "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 5, "output_tokens": 1}}
        self.wfile.write(f"event: message_start\ndata: {json.dumps({'type': 'message_start', 'message': msg})}\n\n".encode())
        self.wfile.flush()
        self.close_connection = True  # drop: no content blocks, no message_delta, no message_stop

s = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
c = anthropic.Anthropic(base_url=f"http://127.0.0.1:{s.server_address[1]}", api_key="x", max_retries=0)
with c.messages.stream(model="claude-opus-5-5", max_tokens=100, messages=[{"role": "user", "content": "hi"}]) as st:
    m = st.get_final_message()
print(m.content, m.stop_reason)   # [] None   (expected: an exception, as in the TypeScript SDK)
```

Expected: an exception, for example `APIConnectionError`, when the stream ends without `message_stop`. The TypeScript SDK does this.

Workaround for harness authors: if `stop_reason is None`, treat the response as incomplete and retry the turn.
