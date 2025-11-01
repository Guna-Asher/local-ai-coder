import ollama
import logging
from typing import List, Dict, Any, Optional
import asyncio
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

class OllamaClient:
    def __init__(self):
        self.client = ollama.Client(host='http://localhost:11434')
        self.available_models = []
        self.default_model = "deepseek-coder:6.7b"
        self._executor = ThreadPoolExecutor(max_workers=2)
        
    async def get_models(self) -> List[str]:
        """Get list of available models"""
        try:
            models_response = await asyncio.get_event_loop().run_in_executor(
                self._executor, self.client.list
            )
            self.available_models = [model['name'] for model in models_response.get('models', [])]
            return self.available_models
        except Exception as e:
            logger.error(f"Error getting models: {e}")
            return []
    
    async def generate_response(self, 
                              messages: List[Dict[str, str]], 
                              model: Optional[str] = None,
                              temperature: float = 0.2,
                              max_tokens: int = 4096) -> str:
        """Generate response using Ollama"""
        if model is None:
            model = self.default_model
        
        try:
            # Prepare the messages for Ollama
            ollama_messages = []
            for msg in messages:
                ollama_messages.append({
                    'role': msg['role'],
                    'content': msg['content']
                })
            
            # Generate response
            response = await asyncio.get_event_loop().run_in_executor(
                self._executor,
                lambda: self.client.chat(
                    model=model,
                    messages=ollama_messages,
                    options={
                        'temperature': temperature,
                        'num_predict': max_tokens,
                    }
                )
            )
            
            return response['message']['content']
            
        except Exception as e:
            logger.error(f"Error generating response: {e}")
            return f"Error: {str(e)}"
    
    async def check_health(self) -> bool:
        """Check if Ollama is running and models are available"""
        try:
            models = await self.get_models()
            return len(models) > 0
        except:
            return False

# Global Ollama client instance
ollama_client = OllamaClient()