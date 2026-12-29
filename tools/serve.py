"""Serve test/www. Usage: python serve.py [port] [bind address]. Use 0.0.0.0 to let a phone on the same network open it."""
import functools, os, sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
class Server(ThreadingHTTPServer): request_queue_size = 128   # the default of 5 drops connections when many frames load
www = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "www")
Server((sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 4310),
       functools.partial(SimpleHTTPRequestHandler, directory=www)).serve_forever()
