import os
import json
import hashlib
from typing import List, Dict, Any, Optional
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

class SimpleRAG:
    def __init__(self, persist_directory: str = "data/simple_rag"):
        self.persist_directory = persist_directory
        os.makedirs(self.persist_directory, exist_ok=True)
        self.index_file = os.path.join(self.persist_directory, "index.json")
        self.index = self._load_index()
        
        # Supported file extensions
        self.supported_extensions = {
            '.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.cpp', '.c', '.h',
            '.html', '.css', '.scss', '.php', '.rb', '.go', '.rs', '.swift',
            '.kt', '.md', '.json', '.yaml', '.yml', '.xml', '.sql', '.sh', '.bash'
        }
    
    def _load_index(self) -> Dict[str, Any]:
        """Load index from disk"""
        if os.path.exists(self.index_file):
            try:
                with open(self.index_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading index: {e}")
        return {"chunks": {}, "files": {}}
    
    def _save_index(self):
        """Save index to disk"""
        try:
            with open(self.index_file, 'w') as f:
                json.dump(self.index, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving index: {e}")
    
    def index_codebase(self, project_path: str) -> Dict[str, int]:
        """Index an entire codebase"""
        project_path = os.path.abspath(project_path)
        if not os.path.exists(project_path):
            raise ValueError(f"Project path does not exist: {project_path}")
        
        indexed_files = 0
        indexed_chunks = 0
        
        for root, dirs, files in os.walk(project_path):
            # Skip hidden directories
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ['node_modules', 'venv', '__pycache__']]
            
            for file in files:
                file_path = os.path.join(root, file)
                file_extension = os.path.splitext(file)[1].lower()
                
                if file_extension in self.supported_extensions:
                    try:
                        chunks = self._process_file(file_path)
                        for chunk in chunks:
                            self._index_chunk(chunk)
                            indexed_chunks += 1
                        indexed_files += 1
                        logger.info(f"Indexed {file_path} with {len(chunks)} chunks")
                    except Exception as e:
                        logger.error(f"Error processing {file_path}: {e}")
        
        self._save_index()
        logger.info(f"Indexed {indexed_files} files and {indexed_chunks} chunks total")
        return {"files": indexed_files, "chunks": indexed_chunks}
    
    def _process_file(self, file_path: str) -> List[Dict[str, Any]]:
        """Process a single file and split it into chunks"""
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            chunks = self._split_into_chunks(content, file_path)
            return chunks
        except Exception as e:
            logger.error(f"Error reading file {file_path}: {e}")
            return []
    
    def _split_into_chunks(self, content: str, file_path: str, max_chunk_size: int = 1000) -> List[Dict[str, Any]]:
        """Split content into manageable chunks"""
        lines = content.split('\n')
        chunks = []
        current_chunk = []
        current_size = 0
        
        for line_num, line in enumerate(lines, 1):
            line_size = len(line)
            if current_size + line_size > max_chunk_size and current_chunk:
                chunk_text = '\n'.join(current_chunk)
                chunks.append({
                    'content': chunk_text,
                    'file_path': file_path,
                    'line_start': line_num - len(current_chunk),
                    'line_end': line_num - 1,
                    'language': self._get_language(file_path)
                })
                current_chunk = [line]
                current_size = line_size
            else:
                current_chunk.append(line)
                current_size += line_size
        
        if current_chunk:
            chunk_text = '\n'.join(current_chunk)
            chunks.append({
                'content': chunk_text,
                'file_path': file_path,
                'line_start': len(lines) - len(current_chunk) + 1,
                'line_end': len(lines),
                'language': self._get_language(file_path)
            })
        
        return chunks
    
    def _get_language(self, file_path: str) -> str:
        """Get programming language from file extension"""
        ext = os.path.splitext(file_path)[1].lower()
        language_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.jsx': 'javascript',
            '.ts': 'typescript',
            '.tsx': 'typescript',
            '.java': 'java',
            '.cpp': 'cpp',
            '.c': 'c',
            '.h': 'c',
            '.html': 'html',
            '.css': 'css',
            '.php': 'php',
            '.rb': 'ruby',
            '.go': 'go',
            '.rs': 'rust',
            '.swift': 'swift',
            '.kt': 'kotlin',
            '.md': 'markdown'
        }
        return language_map.get(ext, 'text')
    
    def _index_chunk(self, chunk: Dict[str, Any]):
        """Index a single chunk of code"""
        chunk_id = hashlib.md5(
            f"{chunk['file_path']}:{chunk['line_start']}:{chunk['line_end']}".encode()
        ).hexdigest()
        
        self.index["chunks"][chunk_id] = chunk
        if chunk['file_path'] not in self.index["files"]:
            self.index["files"][chunk['file_path']] = []
        self.index["files"][chunk['file_path']].append(chunk_id)
    
    def search(self, query: str, n_results: int = 5, file_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """Simple keyword-based search (will be improved later)"""
        query_terms = query.lower().split()
        results = []
        
        for chunk_id, chunk in self.index["chunks"].items():
            if file_filter and chunk['file_path'] != file_filter:
                continue
            
            # Simple keyword matching
            content_lower = chunk['content'].lower()
            score = sum(1 for term in query_terms if term in content_lower)
            
            if score > 0:
                results.append({
                    'chunk': chunk,
                    'score': score
                })
        
        # Sort by score and return top n
        results.sort(key=lambda x: x['score'], reverse=True)
        return [result['chunk'] for result in results[:n_results]]
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the indexed collection"""
        return {
            "total_chunks": len(self.index["chunks"]),
            "total_files": len(self.index["files"]),
            "collection_name": "simple_rag"
        }
    
    def clear_index(self):
        """Clear the entire index"""
        self.index = {"chunks": {}, "files": {}}
        self._save_index()
        return True

# Global simple RAG instance
simple_rag = SimpleRAG()