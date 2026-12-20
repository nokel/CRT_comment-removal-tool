"""Optional browser UI. Bind to an ephemeral loopback port only."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import webbrowser
import feedback
from engine import process, restore, LIMIT


class Editor(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime='application/json', status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; "
                         "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') != self.server.address:
            return self.reply(b'{}', status=404)
        if self.path == '/guide':
            page = Path(__file__).with_name('guide.html').read_bytes()
            return self.reply(page.replace(b'href="http://127.0.0.1:42571/"', b'href="/"'), 'text/html')
        if self.path != '/':
            return self.reply(b'{}', status=404)
        self.reply(Path(__file__).with_name('editor.html').read_bytes(), 'text/html')

    def do_POST(self):
        if (self.headers.get('Host') != self.server.address or
                self.headers.get('Origin') != 'http://' + self.server.address or
                self.headers.get('Content-Type') != 'application/json' or
                self.path not in ('/remove', '/restore', '/examples', '/train')):
            return self.reply(b'{}', status=403)
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= LIMIT * 12:
                raise ValueError('Invalid request size.')
            body = json.loads(self.rfile.read(length))
            if self.path == '/examples':
                answer = feedback.load()
            elif self.path == '/train':
                answer = feedback.save(body['rows'], body['revision'])
            elif self.path == '/remove':
                answer = process(body['code'], body['language'], remove_docs=body['remove_docs'],
                                 decisions=body.get('decisions'))
                data = body['code'].encode()
                for c in answer['comments']:
                    c['text'] = data[c['start']:c['end']].decode()
            else:
                answer = dict(code=restore(body['code'], body['undo']))
            self.reply(json.dumps(answer).encode())
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as err:
            self.reply(json.dumps({'error': str(err)}).encode(), status=400)


def serve(no_browser, port=0):
    with ThreadingHTTPServer(('127.0.0.1', port), Editor) as server:
        server.address = '127.0.0.1:' + str(server.server_port)
        url = 'http://' + server.address + '/'
        print(f'crt is running at {url}  (Ctrl+C to stop)', flush=True)
        if not no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
