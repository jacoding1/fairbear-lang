#!/usr/bin/env python3
"""
Fairbear Language Server Protocol Implementation

Provides real-time language support for Fairbear programming language including:
- Syntax highlighting
- Error diagnostics
- Auto-completion
- Go-to-definition
- Hover information

Usage:
    python fairbear_lsp.py
    # Or via CLI: python fairbear.py langserver
"""

import json
import sys
import re
from pathlib import Path
from typing import Dict, List, Optional, Any
import tempfile
import subprocess

# Import Fairbear compiler components
import fairbearc

class FairbearLanguageServer:
    """Language Server Protocol implementation for Fairbear"""
    
    def __init__(self):
        self.documents: Dict[str, str] = {}
        self.project_root = Path(__file__).parent
        
    def start(self):
        """Start the LSP server"""
        print("Fairbear Language Server starting...", file=sys.stderr)
        
        while True:
            try:
                # Read LSP message
                message = self.read_message()
                if message is None:
                    break
                    
                # Process message
                response = self.handle_message(message)
                
                # Send response
                if response:
                    self.send_message(response)
                    
            except Exception as e:
                print(f"LSP Error: {e}", file=sys.stderr)
                break
    
    def read_message(self) -> Optional[Dict]:
        """Read an LSP message from stdin"""
        try:
            # Read headers
            headers = {}
            while True:
                line = sys.stdin.readline()
                if not line:
                    return None
                line = line.strip()
                if not line:
                    break
                key, value = line.split(': ', 1)
                headers[key] = value
            
            # Read content
            content_length = int(headers.get('Content-Length', 0))
            if content_length == 0:
                return None
                
            content = sys.stdin.read(content_length)
            return json.loads(content)
            
        except Exception as e:
            print(f"Error reading message: {e}", file=sys.stderr)
            return None
    
    def send_message(self, message: Dict):
        """Send an LSP message to stdout"""
        content = json.dumps(message)
        content_length = len(content.encode('utf-8'))
        
        response = f"Content-Length: {content_length}\r\n\r\n{content}"
        sys.stdout.write(response)
        sys.stdout.flush()
    
    def handle_message(self, message: Dict) -> Optional[Dict]:
        """Handle an incoming LSP message"""
        method = message.get('method')
        params = message.get('params', {})
        msg_id = message.get('id')
        
        if method == 'initialize' and msg_id is not None:
            return self.handle_initialize(msg_id, params)
        elif method == 'initialized':
            return None
        elif method == 'textDocument/didOpen':
            self.handle_did_open(params)
            return None
        elif method == 'textDocument/didChange':
            self.handle_did_change(params)
            return None
        elif method == 'textDocument/didSave':
            self.handle_did_save(params)
            return None
        elif method == 'textDocument/completion' and msg_id is not None:
            return self.handle_completion(msg_id, params)
        elif method == 'textDocument/hover' and msg_id is not None:
            return self.handle_hover(msg_id, params)
        elif method == 'shutdown':
            return {'id': msg_id, 'result': None}
        elif method == 'exit':
            sys.exit(0)
        else:
            print(f"Unhandled method: {method}", file=sys.stderr)
            return None
    
    def handle_initialize(self, msg_id: int, params: Dict) -> Dict:
        """Handle initialize request"""
        return {
            'id': msg_id,
            'result': {
                'capabilities': {
                    'textDocumentSync': 1,  # Full document sync
                    'completionProvider': {
                        'triggerCharacters': ['.', ' ']
                    },
                    'hoverProvider': True,
                    'diagnosticProvider': True
                },
                'serverInfo': {
                    'name': 'Fairbear Language Server',
                    'version': '1.0.0'
                }
            }
        }
    
    def handle_did_open(self, params: Dict):
        """Handle textDocument/didOpen notification"""
        doc = params['textDocument']
        uri = doc['uri']
        text = doc['text']
        
        self.documents[uri] = text
        self.send_diagnostics(uri, text)
    
    def handle_did_change(self, params: Dict):
        """Handle textDocument/didChange notification"""
        doc = params['textDocument']
        uri = doc['uri']
        changes = params['contentChanges']
        
        # For full document sync, just take the new text
        if changes:
            self.documents[uri] = changes[0]['text']
            self.send_diagnostics(uri, changes[0]['text'])
    
    def handle_did_save(self, params: Dict):
        """Handle textDocument/didSave notification"""
        doc = params['textDocument']
        uri = doc['uri']
        
        if uri in self.documents:
            self.send_diagnostics(uri, self.documents[uri])
    
    def handle_completion(self, msg_id: int, params: Dict) -> Dict:
        """Handle textDocument/completion request"""
        uri = params['textDocument']['uri']
        position = params['position']
        
        if uri not in self.documents:
            return {'id': msg_id, 'result': []}
        
        text = self.documents[uri]
        completions = self.get_completions(text, position)
        
        return {
            'id': msg_id,
            'result': completions
        }
    
    def handle_hover(self, msg_id: int, params: Dict) -> Dict:
        """Handle textDocument/hover request"""
        uri = params['textDocument']['uri']
        position = params['position']
        
        if uri not in self.documents:
            return {'id': msg_id, 'result': None}
        
        text = self.documents[uri]
        hover_info = self.get_hover_info(text, position)
        
        return {
            'id': msg_id,
            'result': hover_info
        }
    
    def send_diagnostics(self, uri: str, text: str):
        """Send diagnostics for a document"""
        diagnostics = self.get_diagnostics(text)
        
        notification = {
            'method': 'textDocument/publishDiagnostics',
            'params': {
                'uri': uri,
                'diagnostics': diagnostics
            }
        }
        
        self.send_message(notification)
    
    def get_diagnostics(self, text: str) -> List[Dict]:
        """Get diagnostics (errors/warnings) for Fairbear code"""
        diagnostics = []
        
        try:
            # Write text to temporary file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.farrin', delete=False) as tmp_farrin:
                tmp_farrin.write(text)
                tmp_farrin_path = tmp_farrin.name
            
            with tempfile.NamedTemporaryFile(mode='w', suffix='.c', delete=False) as tmp_c:
                tmp_c_path = tmp_c.name
            
            # Try to compile with Fairbear compiler
            fairbearc_py = self.project_root / "fairbearc.py"
            cmd = [sys.executable, str(fairbearc_py), tmp_farrin_path, tmp_c_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                # Parse error messages
                error_text = result.stderr
                diagnostics.extend(self.parse_error_messages(error_text))
            
            # Clean up temp files
            Path(tmp_farrin_path).unlink(missing_ok=True)
            Path(tmp_c_path).unlink(missing_ok=True)
            
        except Exception as e:
            print(f"Error getting diagnostics: {e}", file=sys.stderr)
        
        return diagnostics
    
    def parse_error_messages(self, error_text: str) -> List[Dict]:
        """Parse Fairbear compiler error messages into LSP diagnostics"""
        diagnostics = []
        
        # Split error text into lines
        lines = error_text.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Create a diagnostic for each error line
            diagnostic = {
                'range': {
                    'start': {'line': 0, 'character': 0},
                    'end': {'line': 0, 'character': 100}
                },
                'severity': 1,  # Error
                'message': line,
                'source': 'Fairbear'
            }
            diagnostics.append(diagnostic)
        
        return diagnostics
    
    def get_completions(self, text: str, position: Dict) -> List[Dict]:
        """Get auto-completion suggestions"""
        completions = []
        
        # Basic Fairbear keywords
        keywords = [
            'program', 'function', 'let', 'be', 'a', 'set', 'to', 'if', 'else',
            'while', 'for', 'each', 'in', 'return', 'print', 'match', 'when',
            'otherwise', 'structure', 'enum', 'Number', 'Text', 'Boolean',
            'true', 'false', 'and', 'or', 'not', 'is', 'plus', 'minus',
            'times', 'divided', 'by', 'less', 'than', 'greater', 'equal'
        ]
        
        for keyword in keywords:
            completions.append({
                'label': keyword,
                'kind': 14,  # Keyword
                'detail': f'Fairbear keyword: {keyword}'
            })
        
        # Add type completions
        types = ['Number', 'Text', 'Boolean', 'list of Number', 'list of Text']
        for type_name in types:
            completions.append({
                'label': type_name,
                'kind': 7,  # Class (type)
                'detail': f'Fairbear type: {type_name}'
            })
        
        return completions
    
    def get_hover_info(self, text: str, position: Dict) -> Optional[Dict]:
        """Get hover information for a symbol"""
        # For now, return basic info
        return {
            'contents': {
                'kind': 'markdown',
                'value': '**Fairbear Language**\n\nHover information coming soon!'
            }
        }

def main():
    """Main entry point for the language server"""
    server = FairbearLanguageServer()
    server.start()

if __name__ == "__main__":
    main()
