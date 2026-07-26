"""
AI Research Agent Server
Standard library Python HTTP Server for local web studio hosting & arXiv API proxying.
"""

import http.server
import socketserver
import os
import urllib.request
import urllib.parse
import json

PORT = 8000
DIRECTORY = os.path.dirname(os.path.abspath(__file__))

class ResearchAgentHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        
        # API Proxy for arXiv searches to prevent CORS issues in browser
        if parsed_path.path == '/api/arxiv':
            query_params = urllib.parse.parse_qs(parsed_path.query)
            search_query = query_params.get('search_query', ['cat:cs.AI'])[0]
            max_results = query_params.get('max_results', ['5'])[0]
            
            arxiv_url = f"http://export.arxiv.org/api/query?search_query={urllib.parse.quote(search_query)}&start=0&max_results={max_results}"
            
            try:
                req = urllib.request.Request(
                    arxiv_url, 
                    headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AIResearchAgent/1.0'}
                )
                with urllib.request.urlopen(req, timeout=10) as response:
                    content = response.read().decode('utf-8')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/xml; charset=utf-8')
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.end_headers()
                    self.wfile.write(content.encode('utf-8'))
                    return
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': str(e)}).encode('utf-8'))
                return

        return super().do_GET()

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def main():
    os.chdir(DIRECTORY)
    with socketserver.TCPServer(("", PORT), ResearchAgentHandler) as httpd:
        print("==================================================")
        print(f"[+] AI Research Agent Web Studio Running!")
        print(f"[+] Local Web Interface: http://localhost:{PORT}")
        print("==================================================")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server.")

if __name__ == "__main__":
    main()
