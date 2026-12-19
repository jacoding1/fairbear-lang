#!/usr/bin/env python3
"""
Fairbear Code Formatter

Provides consistent code formatting for Fairbear programming language.
Implements the "one-true formatter" promised in Design Principles.

Usage:
    python fairbear_fmt.py <file>
    # Or via CLI: python fairbear.py fmt <file>
"""

import sys
import re
from pathlib import Path
from typing import List, Optional

class FairbearFormatter:
    """Fairbear code formatter implementing consistent style"""
    
    def __init__(self):
        self.indent_size = 4
        self.current_indent = 0
        
    def format_file(self, file_path: Path) -> str:
        """Format a Fairbear file and return the formatted content"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            return self.format_code(content)
            
        except Exception as e:
            print(f"Error reading file {file_path}: {e}", file=sys.stderr)
            return ""
    
    def format_code(self, code: str) -> str:
        """Format Fairbear code string"""
        lines = code.split('\n')
        formatted_lines = []
        self.current_indent = 0
        
        for line in lines:
            formatted_line = self.format_line(line.strip())
            if formatted_line is not None:
                formatted_lines.append(formatted_line)
        
        return '\n'.join(formatted_lines)
    
    def format_line(self, line: str) -> Optional[str]:
        """Format a single line of Fairbear code"""
        # Skip empty lines
        if not line:
            return ""
        
        # Skip comments (preserve them as-is but with proper indentation)
        if line.startswith('#'):
            return self.get_indent() + line
        
        # Handle dedent keywords first (before processing the line)
        if self.is_dedent_keyword(line):
            self.current_indent = max(0, self.current_indent - 1)
        
        # Format the line content
        formatted = self.format_line_content(line)
        
        # Add proper indentation
        result = self.get_indent() + formatted
        
        # Handle indent keywords (after processing the line)
        if self.is_indent_keyword(line):
            self.current_indent += 1
        
        return result
    
    def format_line_content(self, line: str) -> str:
        """Format the content of a line (without indentation)"""
        # Normalize whitespace around operators
        line = self.normalize_operators(line)
        
        # Normalize keywords and structure
        line = self.normalize_keywords(line)
        
        # Clean up extra whitespace
        line = re.sub(r'\s+', ' ', line).strip()
        
        return line
    
    def normalize_operators(self, line: str) -> str:
        """Normalize spacing around operators"""
        # Add spaces around comparison operators
        line = re.sub(r'\s*(is\s+less\s+than)\s*', r' \1 ', line)
        line = re.sub(r'\s*(is\s+greater\s+than)\s*', r' \1 ', line)
        line = re.sub(r'\s*(is\s+equal\s+to)\s*', r' \1 ', line)
        line = re.sub(r'\s*(is\s+not\s+equal\s+to)\s*', r' \1 ', line)
        
        # Add spaces around arithmetic operators
        line = re.sub(r'\s*(plus)\s*', r' \1 ', line)
        line = re.sub(r'\s*(minus)\s*', r' \1 ', line)
        line = re.sub(r'\s*(times)\s*', r' \1 ', line)
        line = re.sub(r'\s*(divided\s+by)\s*', r' \1 ', line)
        
        # Add spaces around logical operators
        line = re.sub(r'\s*(and)\s*', r' \1 ', line)
        line = re.sub(r'\s*(or)\s*', r' \1 ', line)
        
        return line
    
    def normalize_keywords(self, line: str) -> str:
        """Normalize keyword spacing and structure"""
        # Normalize variable declarations
        line = re.sub(r'\s*let\s+(\w+)\s+be\s+a\s+', r'let \1 be a ', line)
        line = re.sub(r'\s*set\s+(\w+)\s+to\s+', r'set \1 to ', line)
        
        # Normalize function definitions
        line = re.sub(r'\s*function\s+(\w+)\s*\(', r'function \1(', line)
        
        # Normalize control structures
        line = re.sub(r'\s*if\s+', r'if ', line)
        line = re.sub(r'\s*else\s+if\s+', r'else if ', line)
        line = re.sub(r'\s*else\s*:', r'else:', line)
        line = re.sub(r'\s*while\s+', r'while ', line)
        line = re.sub(r'\s*for\s+each\s+', r'for each ', line)
        
        # Normalize match statements
        line = re.sub(r'\s*match\s+', r'match ', line)
        line = re.sub(r'\s*when\s+', r'when ', line)
        line = re.sub(r'\s*otherwise\s*:', r'otherwise:', line)
        
        # Normalize structure and enum definitions
        line = re.sub(r'\s*structure\s+(\w+)\s*:', r'structure \1:', line)
        line = re.sub(r'\s*enum\s+(\w+)\s*:', r'enum \1:', line)
        
        return line
    
    def is_indent_keyword(self, line: str) -> bool:
        """Check if line contains a keyword that increases indentation"""
        indent_patterns = [
            r'^\s*if\s+',
            r'^\s*else\s*:',
            r'^\s*else\s+if\s+',
            r'^\s*while\s+',
            r'^\s*for\s+each\s+',
            r'^\s*function\s+\w+.*:',
            r'^\s*program\s*:',
            r'^\s*structure\s+\w+\s*:',
            r'^\s*enum\s+\w+\s*:',
            r'^\s*match\s+',
            r'^\s*when\s+.*:',
            r'^\s*otherwise\s*:'
        ]
        
        for pattern in indent_patterns:
            if re.match(pattern, line):
                return True
        return False
    
    def is_dedent_keyword(self, line: str) -> bool:
        """Check if line contains a keyword that decreases indentation"""
        dedent_patterns = [
            r'^\s*else\s*:',
            r'^\s*else\s+if\s+',
            r'^\s*when\s+.*:',
            r'^\s*otherwise\s*:'
        ]
        
        for pattern in dedent_patterns:
            if re.match(pattern, line):
                return True
        return False
    
    def get_indent(self) -> str:
        """Get the current indentation string"""
        return ' ' * (self.current_indent * self.indent_size)

def format_fairbear_file(file_path: Path, in_place: bool = False) -> bool:
    """Format a Fairbear file"""
    formatter = FairbearFormatter()
    
    try:
        formatted_content = formatter.format_file(file_path)
        
        if not formatted_content:
            return False
        
        if in_place:
            # Write back to the same file
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(formatted_content)
            print(f"Formatted {file_path}")
        else:
            # Print to stdout
            print(formatted_content)
        
        return True
        
    except Exception as e:
        print(f"Error formatting {file_path}: {e}", file=sys.stderr)
        return False

def main():
    """Main entry point for the formatter"""
    if len(sys.argv) < 2:
        print("Usage: python fairbear_fmt.py <file> [--in-place]")
        return 1
    
    file_path = Path(sys.argv[1])
    in_place = len(sys.argv) > 2 and sys.argv[2] == '--in-place'
    
    if not file_path.exists():
        print(f"Error: File '{file_path}' not found", file=sys.stderr)
        return 1
    
    if not file_path.suffix == '.farrin':
        print(f"Warning: File '{file_path}' does not have .farrin extension", file=sys.stderr)
    
    success = format_fairbear_file(file_path, in_place)
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
