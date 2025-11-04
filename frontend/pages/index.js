import { useState, useEffect, useRef } from 'react'
import axios from 'axios'
import { ChevronRight, ChevronDown, File, Folder, FolderOpen, Copy, Check, Settings, MessageSquare, Code, Zap } from 'lucide-react'

const API_BASE = 'http://localhost:8000'

export default function Chat() {
  const [sessions, setSessions] = useState([])
  const [currentSession, setCurrentSession] = useState(null)
  const [messages, setMessages] = useState([])
  const [inputMessage, setInputMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [useRAG, setUseRAG] = useState(true)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [sidebarView, setSidebarView] = useState('sessions') // 'sessions' or 'files'
  const [fileTree, setFileTree] = useState([])
  const [expandedFolders, setExpandedFolders] = useState(new Set(['.']))
  const [selectedFile, setSelectedFile] = useState(null)
  const [fileContent, setFileContent] = useState('')
  const [copiedBlocks, setCopiedBlocks] = useState(new Set())
  const [fileTreeCache, setFileTreeCache] = useState({})
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)

  // Load sessions on component mount
  useEffect(() => {
    loadSessions()
    loadFileTree()
  }, [])

  // Scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 200) + 'px'
    }
  }, [inputMessage])

  const loadSessions = async () => {
    try {
      const response = await axios.get(`${API_BASE}/sessions`)
      setSessions(response.data)
      if (response.data.length > 0 && !currentSession) {
        setCurrentSession(response.data[0])
        loadMessages(response.data[0].id)
      }
    } catch (error) {
      console.error('Error loading sessions:', error)
    }
  }

  const loadFileTree = async (path = '.') => {
    try {
      // Check cache first
      if (fileTreeCache[path]) {
        return fileTreeCache[path]
      }

      const response = await axios.get(`${API_BASE}/files`, { params: { path } })
      const items = response.data.items

      // Cache the result
      setFileTreeCache(prev => ({
        ...prev,
        [path]: items
      }))

      // If loading root, set file tree
      if (path === '.') {
        setFileTree(items)
      } else {
        // Update parent item with children
        setFileTree(prev => updateFileTreeWithChildren(prev, path, items))
      }

      return items
    } catch (error) {
      console.error('Error loading file tree:', error)
      return []
    }
  }

  const updateFileTreeWithChildren = (tree, path, children) => {
    return tree.map(item => {
      if (item.path === path) {
        return { ...item, children }
      }
      if (item.children) {
        return { ...item, children: updateFileTreeWithChildren(item.children, path, children) }
      }
      return item
    })
  }

  const loadFileContent = async (filePath) => {
    try {
      const response = await axios.get(`${API_BASE}/file`, { params: { path: filePath } })
      setFileContent(response.data.content)
      setSelectedFile(filePath)
    } catch (error) {
      console.error('Error loading file content:', error)
    }
  }

  const toggleFolder = (path) => {
    const newExpanded = new Set(expandedFolders)
    if (newExpanded.has(path)) {
      newExpanded.delete(path)
    } else {
      newExpanded.add(path)
    }
    setExpandedFolders(newExpanded)
  }

  const copyToClipboard = async (text, blockId) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedBlocks(prev => new Set([...prev, blockId]))
      setTimeout(() => {
        setCopiedBlocks(prev => {
          const newSet = new Set(prev)
          newSet.delete(blockId)
          return newSet
        })
      }, 2000)
    } catch (error) {
      console.error('Error copying to clipboard:', error)
    }
  }

  // Global function for HTML onclick handlers
  useEffect(() => {
    window.copyCodeBlock = (blockId) => {
      const container = document.querySelector(`[data-block-id="${blockId}"]`)
      if (container) {
        const code = decodeURIComponent(container.getAttribute('data-code'))
        copyToClipboard(code, blockId)
      }
    }
  }, [])

  const loadMessages = async (sessionId) => {
    try {
      const response = await axios.get(`${API_BASE}/sessions/${sessionId}`)
      setMessages(response.data.messages || [])
    } catch (error) {
      console.error('Error loading messages:', error)
    }
  }

  const createNewSession = async () => {
    try {
      const response = await axios.post(`${API_BASE}/sessions`, null, {
        params: { name: 'New Chat' }
      })
      const newSession = response.data
      setSessions(prev => [newSession, ...prev])
      setCurrentSession(newSession)
      setMessages([])
    } catch (error) {
      console.error('Error creating session:', error)
    }
  }

  const sendMessage = async () => {
    if (!inputMessage.trim() || !currentSession || isLoading) return

    const userMessage = inputMessage
    setInputMessage('')
    setIsLoading(true)

    // Add user message immediately
    const newUserMessage = {
      role: 'user',
      content: userMessage,
      timestamp: new Date().toISOString()
    }
    setMessages(prev => [...prev, newUserMessage])

    try {
      const response = await axios.post(`${API_BASE}/chat`, {
        message: userMessage,
        session_id: currentSession.id,
        use_rag: useRAG,
        rag_n_results: 3
      })

      // Add assistant response
      const assistantMessage = {
        role: 'assistant',
        content: response.data.response,
        timestamp: new Date().toISOString(),
        context_used: response.data.context_used
      }
      setMessages(prev => [...prev, assistantMessage])

      // Update session name based on first message
      if (messages.length === 0) {
        const newName = userMessage.slice(0, 50) + (userMessage.length > 50 ? '...' : '')
        await updateSessionName(currentSession.id, newName)
        loadSessions()
      }
    } catch (error) {
      console.error('Error sending message:', error)
      const errorMessage = {
        role: 'assistant',
        content: 'Sorry, I encountered an error. Please try again.',
        timestamp: new Date().toISOString()
      }
      setMessages(prev => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  const updateSessionName = async (sessionId, name) => {
    try {
      // Note: We'll need to add this endpoint to the backend
      // For now, we'll just reload sessions to get updated names
      await loadSessions()
    } catch (error) {
      console.error('Error updating session name:', error)
    }
  }

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  const selectSession = (session) => {
    setCurrentSession(session)
    loadMessages(session.id)
  }

  const formatMessage = (content) => {
    // Simple text formatting - convert line breaks to HTML
    return content
      .replace(/\n/g, '<br>')
      .replace(/```(\w+)?\n([\s\S]*?)```/g, (match, lang, code) => {
        const language = lang || 'text'
        const escapedCode = escapeHtml(code.trim())
        const blockId = `code-block-${Math.random().toString(36).substr(2, 9)}`
        return `<div class="code-block-container" data-block-id="${blockId}" data-language="${language}" data-code="${encodeURIComponent(code.trim())}">
          <button class="code-copy-btn" onclick="window.copyCodeBlock('${blockId}')">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
              <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
            </svg>
            Copy
          </button>
          <pre class="code-block"><code class="language-${language}">${escapedCode}</code></pre>
        </div>`
      })
      .replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>')
  }
    // Format code blocks with Monaco Editor

  const escapeHtml = (text) => {
    const div = document.createElement('div')
    div.textContent = text
    return div.innerHTML
  }

  const getSessionDisplayName = (session) => {
    if (session.name && session.name !== 'New Chat') {
      return session.name
    }
    // Try to get from first message
    const sessionMessages = sessions.find(s => s.id === session.id)?.messages || []
    if (sessionMessages.length > 0) {
      const firstUserMessage = sessionMessages.find(m => m.role === 'user')
      if (firstUserMessage) {
        return firstUserMessage.content.slice(0, 30) + (firstUserMessage.content.length > 30 ? '...' : '')
      }
    }
    return 'New Chat'
  }

  const renderFileTree = (items, level = 0) => {
    return items.map(item => {
      const isExpanded = expandedFolders.has(item.path)
      const isSelected = selectedFile === item.path

      return (
        <div key={item.path}>
          <div
            className={`file-tree-item ${isSelected ? 'selected' : ''}`}
            style={{ paddingLeft: `${level * 16 + 8}px` }}
            onClick={() => {
              if (item.is_directory) {
                toggleFolder(item.path)
                // Load subdirectory contents when expanded
                if (!isExpanded) {
                  loadFileTree(item.path)
                }
              } else {
                loadFileContent(item.path)
              }
            }}
          >
            {item.is_directory ? (
              isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />
            ) : (
              <File size={14} />
            )}
            {item.is_directory ? (
              isExpanded ? <FolderOpen size={14} /> : <Folder size={14} />
            ) : (
              <File size={14} />
            )}
            <span className="file-name">{item.name}</span>
          </div>
          {item.is_directory && isExpanded && item.children && (
            <div>
              {renderFileTree(item.children, level + 1)}
            </div>
          )}
        </div>
      )
    })
  }

  return (
    <div className="app">
      {/* Sidebar */}
      <div className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
          <div style={{ display: 'flex', gap: '8px', marginBottom: '16px' }}>
            <button
              className={`sidebar-tab ${sidebarView === 'sessions' ? 'active' : ''}`}
              onClick={() => setSidebarView('sessions')}
            >
              <MessageSquare size={16} />
              Chats
            </button>
            <button
              className={`sidebar-tab ${sidebarView === 'files' ? 'active' : ''}`}
              onClick={() => setSidebarView('files')}
            >
              <Code size={16} />
              Files
            </button>
          </div>

          {sidebarView === 'sessions' && (
            <button className="new-chat-btn" onClick={createNewSession}>
              <span>+</span>
              New chat
            </button>
          )}
        </div>

        {sidebarView === 'sessions' ? (
          <div className="sidebar-sessions">
            {sessions.map(session => (
              <div
                key={session.id}
                className={`session-item ${currentSession?.id === session.id ? 'active' : ''}`}
                onClick={() => selectSession(session)}
              >
                <span className="session-icon">💬</span>
                <span className="session-name">
                  {getSessionDisplayName(session)}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <div className="file-tree">
            {renderFileTree(fileTree)}
          </div>
        )}

        <div className="sidebar-footer">
          <div className="rag-toggle">
            <label>
              <input
                type="checkbox"
                checked={useRAG}
                onChange={(e) => setUseRAG(e.target.checked)}
              />
              <span className="toggle-slider"></span>
            </label>
            <span>Code Context</span>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="main-content">
        {/* Header */}
        <div className="chat-header">
          <button
            className="menu-toggle"
            onClick={() => setSidebarOpen(!sidebarOpen)}
          >
            ☰
          </button>
          <div className="chat-title">
            {currentSession ? getSessionDisplayName(currentSession) : 'DeepSeek AI Coder'}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
            <div className="rag-toggle">
              <label>
                <input
                  type="checkbox"
                  checked={useRAG}
                  onChange={(e) => setUseRAG(e.target.checked)}
                />
                <span className="toggle-slider"></span>
              </label>
              <span>Code Context</span>
            </div>
            <button className="settings-btn">
              <Settings size={16} />
            </button>
          </div>
        </div>

        {/* Messages */}
        <div className="chat-messages">
          {messages.length === 0 ? (
            <div style={{ 
              textAlign: 'center', 
              color: '#8e8ea0', 
              marginTop: '100px',
              maxWidth: '600px',
              margin: '100px auto 0'
            }}>
              <h1 style={{
                fontSize: '36px',
                fontWeight: '700',
                marginBottom: '16px',
                background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
                backgroundClip: 'text'
              }}>
                DeepSeek AI Coder
              </h1>
              <p style={{ fontSize: '18px', marginBottom: '32px', color: '#a0aec0' }}>
                Unlimited AI-powered coding assistant with advanced file navigation and code generation
              </p>
              <div style={{ 
                display: 'grid', 
                gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', 
                gap: '12px',
                marginTop: '32px'
              }}>
                <div style={{ 
                  padding: '16px', 
                  backgroundColor: '#40414f', 
                  borderRadius: '8px',
                  cursor: 'pointer',
                  border: '1px solid #565869'
                }} onClick={() => setInputMessage('Explain the fibonacci function in my codebase')}>
                  <div style={{ fontWeight: '600', marginBottom: '4px' }}>Explain code</div>
                  <div style={{ fontSize: '12px', color: '#8e8ea0' }}>Understand specific functions</div>
                </div>
                <div style={{ 
                  padding: '16px', 
                  backgroundColor: '#40414f', 
                  borderRadius: '8px',
                  cursor: 'pointer',
                  border: '1px solid #565869'
                }} onClick={() => setInputMessage('How can I improve the error handling in my project?')}>
                  <div style={{ fontWeight: '600', marginBottom: '4px' }}>Code review</div>
                  <div style={{ fontSize: '12px', color: '#8e8ea0' }}>Get suggestions for improvements</div>
                </div>
                <div style={{ 
                  padding: '16px', 
                  backgroundColor: '#40414f', 
                  borderRadius: '8px',
                  cursor: 'pointer',
                  border: '1px solid #565869'
                }} onClick={() => setInputMessage('Write a Python function to process JSON data')}>
                  <div style={{ fontWeight: '600', marginBottom: '4px' }}>Generate code</div>
                  <div style={{ fontSize: '12px', color: '#8e8ea0' }}>Create new functions and classes</div>
                </div>
              </div>
            </div>
          ) : (
            messages.map((message, index) => (
              <div key={index} className={`message ${message.role}`}>
                <div className="message-avatar">
                  {message.role === 'user' ? 'U' : 'AI'}
                </div>
                <div className="message-content">
                  <div 
                    dangerouslySetInnerHTML={{ 
                      __html: formatMessage(message.content)
                    }} 
                  />
                  {message.context_used && (
                    <div className="context-used">
                      <strong>Context from:</strong> {message.context_used.join(', ')}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          {isLoading && (
            <div className="message assistant">
              <div className="message-avatar">AI</div>
              <div className="message-content">
                <div className="typing-indicator">
                  <div className="typing-dot"></div>
                  <div className="typing-dot"></div>
                  <div className="typing-dot"></div>
                </div>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input Area */}
        <div className="chat-input-container">
          <div className="chat-input-wrapper">
            <textarea
              ref={textareaRef}
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              onKeyPress={handleKeyPress}
              placeholder="Message Local AI Coder..."
              disabled={isLoading}
              className="chat-input"
              rows="1"
            />
            <button 
              onClick={sendMessage} 
              disabled={isLoading || !inputMessage.trim()}
              className="send-button"
            >
              ↑
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}