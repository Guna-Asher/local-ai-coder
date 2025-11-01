import os
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from typing import List, Dict, Any, Optional
import logging
import hashlib
from pathlib import Path

logger = logging.getLogger(__name__)

class RAGModule:
    def __init__(self, persist_directory: str = "data/chromadb"):
        self.persist_directory = persist_directory
        os.makedirs(self.persist_directory, exist_ok=True)
        
        # Initialize ChromaDB client
        self.client = chromadb.PersistentClient(path=self.persist_directory)
        
        # Initialize embedding model
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        
        # Collection for code snippets
        self.collection = self.client.get_or_create_collection(
            name="code_snippets",
            metadata={"description": "Code snippets for RAG"}
        )
        
        # Supported file extensions for code indexing
        self.supported_extensions = {
            '.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.cpp', '.c', '.h',
            '.html', '.css', '.scss', '.php', '.rb', '.go', '.rs', '.swift',
            '.kt', '.md', '.json', '.yaml', '.yml', '.xml', '.sql', '.sh', '.bash'
        }
    
    def index_codebase(self, project_path: str) -> Dict[str, int]:
        """Index an entire codebase by walking through the directory"""
        project_path = os.path.abspath(project_path)
        if not os.path.exists(project_path):
            raise ValueError(f"Project path does not exist: {project_path}")
        
        indexed_files = 0
        indexed_chunks = 0
        
        for root, dirs, files in os.walk(project_path):
            # Skip hidden directories (like .git, node_modules, etc.)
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
        
        logger.info(f"Indexed {indexed_files} files and {indexed_chunks} chunks total")
        return {"files": indexed_files, "chunks": indexed_chunks}
    
    def _process_file(self, file_path: str) -> List[Dict[str, Any]]:
        """Process a single file and split it into chunks"""
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            # Split file into logical chunks (functions, classes, etc.)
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
                # Save current chunk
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
        
        # Add the last chunk if any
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
        # Create unique ID for the chunk
        chunk_id = hashlib.md5(
            f"{chunk['file_path']}:{chunk['line_start']}:{chunk['line_end']}".encode()
        ).hexdigest()
        
        # Add to ChromaDB collection
        self.collection.add(
            documents=[chunk['content']],
            metadatas=[{
                'file_path': chunk['file_path'],
                'line_start': chunk['line_start'],
                'line_end': chunk['line_end'],
                'language': chunk['language']
            }],
            ids=[chunk_id]
        )
    
    def search(self, query: str, n_results: int = 5, file_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search for relevant code snippets"""
        try:
            where_filter = None
            if file_filter:
                where_filter = {"file_path": {"$eq": file_filter}}
            
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where_filter
            )
            
            formatted_results = []
            for i in range(len(results['documents'][0])):
                formatted_results.append({
                    'content': results['documents'][0][i],
                    'file_path': results['metadatas'][0][i]['file_path'],
                    'line_start': results['metadatas'][0][i]['line_start'],
                    'line_end': results['metadatas'][0][i]['line_end'],
                    'language': results['metadatas'][0][i]['language'],
                    'distance': results['distances'][0][i] if results['distances'] else None
                })
            
            return formatted_results
        except Exception as e:
            logger.error(f"Error searching: {e}")
            return []
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the indexed collection"""
        try:
            count = self.collection.count()
            return {
                "total_chunks": count,
                "collection_name": "code_snippets"
            }
        except Exception as e:
            logger.error(f"Error getting collection stats: {e}")
            return {"total_chunks": 0, "collection_name": "code_snippets"}
    
    def clear_index(self):
        """Clear the entire index"""
        try:
            self.client.delete_collection("code_snippets")
            self.collection = self.client.get_or_create_collection("code_snippets")
            return True
        except Exception as e:
            logger.error(f"Error clearing index: {e}")
            return False

# Global RAG module instance
rag_module = RAGModule()