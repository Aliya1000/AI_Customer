import React, { useEffect, useRef, useState } from 'react';
import {
  getApiBaseUrl,
  getTraineeId,
  setApiBaseUrl,
  setTraineeId,
  simApi
} from './api';

const SCENARIO_ICONS = {
  damaged_product: '📦',
  delayed_refund: '💸',
  repeated_login_failure: '🔐',
  payment_failure: '💳',
  order_cancellation: '🚫',
  delivery_delay: '🚚',
  wrong_product_received: '🔀',
  product_not_working: '🔌'
};

const PERSONALITY_META = {
  angry: { emoji: '😠', vibe: 'Urgent · Confrontational' },
  polite: { emoji: '🙂', vibe: 'Warm · Cooperative' },
  confused: { emoji: '😕', vibe: 'Unsure · Needs Clarity' },
  impatient: { emoji: '⏳', vibe: 'Hurried · Direct' },
  frustrated: { emoji: '😤', vibe: 'Tired · Skeptical' }
};

const DIFFICULTY_META = {
  easy: { bars: 1, tag: 'Shares clues readily' },
  medium: { bars: 2, tag: 'Gradual detail reveal' },
  hard: { bars: 3, tag: 'Strict · Needs empathy + probing' }
};

function emotionEmoji(emotion) {
  const e = (emotion || '').toLowerCase();
  if (e.includes('angry')) return '😠';
  if (e.includes('frustrat')) return '😤';
  if (e.includes('impatient')) return '⏳';
  if (e.includes('confus')) return '😕';
  if (e.includes('reassur') || e.includes('calm') || e.includes('satisf')) return '😌';
  return '😐';
}

function emotionColor(score) {
  if (score >= 70) return '#10b981';
  if (score >= 45) return '#f59e0b';
  return '#ef4444';
}

function formatTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
}

function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export default function App() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeTab, setActiveTab] = useState('configure'); // 'configure' | 'chat' | 'dashboard'
  const [config, setConfig] = useState(null);
  const [products, setProducts] = useState([]);
  const [dashboard, setDashboard] = useState(null);
  const [historyFilter, setHistoryFilter] = useState('all');

  // Setup selections
  const [selectedScenario, setSelectedScenario] = useState('damaged_product');
  const [selectedPersonality, setSelectedPersonality] = useState('angry');
  const [selectedDifficulty, setSelectedDifficulty] = useState('medium');
  const [selectedProduct, setSelectedProduct] = useState('');

  // Live session state
  const [activeSession, setActiveSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [kbData, setKbData] = useState(null);
  const [showHistoryDrawer, setShowHistoryDrawer] = useState(false);
  const [draftMessage, setDraftMessage] = useState('');
  const [emotionDelta, setEmotionDelta] = useState(null);
  const [isStarting, setIsStarting] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [isEnding, setIsEnding] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [toast, setToast] = useState(null);

  const [traineeIdInput, setTraineeIdInput] = useState(getTraineeId());
  const [apiBaseDisplay, setApiBaseDisplay] = useState(getApiBaseUrl() || window.location.origin);

  const chatEndRef = useRef(null);

  function notify(text, type = 'info') {
    setToast({ text, type });
    setTimeout(() => setToast(null), 3600);
  }

  async function refreshDashboard() {
    try {
      const dash = await simApi.getDashboard();
      setDashboard(dash);
    } catch {
      // handled in initial load
    }
  }

  async function loadKb(simulationId) {
    try {
      const kb = await simApi.getKbSuggestions(simulationId);
      setKbData(kb);
    } catch {
      setKbData(null);
    }
  }

  async function loadInitialData() {
    setErrorMsg('');
    try {
      const [cfg, prods, dash] = await Promise.all([
        simApi.getConfig(),
        simApi.getProducts().catch(() => []),
        simApi.getDashboard()
      ]);
      setConfig(cfg);
      setProducts(Array.isArray(prods) ? prods : []);
      setDashboard(dash);
    } catch (err) {
      setErrorMsg(`Backend connection failed: ${err.message}`);
    }
  }

  useEffect(() => {
    loadInitialData();
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isTyping]);

  async function launchSimulation(scenarioKey, personalityKey, difficultyKey, productName) {
    setErrorMsg('');
    setEmotionDelta(null);
    setIsStarting(true);
    try {
      const created = await simApi.createSession({
        scenario_key: scenarioKey,
        personality: personalityKey,
        difficulty: difficultyKey,
        product_name: productName || null
      });
      setActiveSession(created);
      setMessages([]);
      setKbData(null);
      setActiveTab('chat');
      setIsTyping(true);

      const started = await simApi.startSession(created.simulation_id);
      setActiveSession(started.session);
      setMessages(started.session.messages || [started.opening_message]);
      await Promise.all([loadKb(created.simulation_id), refreshDashboard()]);
    } catch (err) {
      setErrorMsg(`Start failed: ${err.message}`);
      notify(err.message, 'error');
    } finally {
      setIsStarting(false);
      setIsTyping(false);
    }
  }

  function handleQuickRandom() {
    if (!config) return;
    const sc = config.scenarios[Math.floor(Math.random() * config.scenarios.length)].key;
    const p = config.personalities[Math.floor(Math.random() * config.personalities.length)].key;
    const d = config.difficulties[Math.floor(Math.random() * config.difficulties.length)].key;
    setSelectedScenario(sc);
    setSelectedPersonality(p);
    setSelectedDifficulty(d);
    launchSimulation(sc, p, d, '');
  }

  async function handleSendMessage(e) {
    if (e) e.preventDefault();
    const text = draftMessage.trim();
    if (!text || !activeSession || isTyping) return;

    const prevScore = activeSession.emotion_score;
    setErrorMsg('');
    setIsTyping(true);
    try {
      const res = await simApi.sendMessage(activeSession.simulation_id, text);
      setDraftMessage('');
      setActiveSession(res.session);
      setMessages(res.session.messages || []);
      const delta = res.session.emotion_score - prevScore;
      setEmotionDelta(delta !== 0 ? delta : null);
      await Promise.all([loadKb(activeSession.simulation_id), refreshDashboard()]);
    } catch (err) {
      setErrorMsg(`Reply failed: ${err.message}`);
      notify(err.message, 'error');
    } finally {
      setIsTyping(false);
    }
  }

  async function handleEndSimulation() {
    if (!activeSession || isEnding) return;
    setErrorMsg('');
    setIsEnding(true);
    try {
      const ended = await simApi.endSession(activeSession.simulation_id);
      setActiveSession(ended);
      setMessages(ended.messages || []);
      await refreshDashboard();
      notify(`Scored ${ended.evaluation_report?.score ?? '—'}/100!`, 'success');
    } catch (err) {
      setErrorMsg(`Could not end simulation: ${err.message}`);
    } finally {
      setIsEnding(false);
    }
  }

  async function handleOpenOrContinue(simulationId, autoContinue = false) {
    setErrorMsg('');
    setEmotionDelta(null);
    try {
      const sess = autoContinue
        ? await simApi.continueSession(simulationId)
        : await simApi.getSession(simulationId);
      setActiveSession(sess);
      setMessages(sess.messages || []);
      setActiveTab('chat');
      await Promise.all([loadKb(simulationId), refreshDashboard()]);
    } catch (err) {
      setErrorMsg(`Could not open session: ${err.message}`);
    }
  }

  function handleChangeApiUrl() {
    const next = window.prompt('Enter Backend Base URL:', apiBaseDisplay);
    if (!next) return;
    setApiBaseUrl(next);
    setApiBaseDisplay(next.trim());
    loadInitialData();
  }

  function handleTraineeSwitch(e) {
    e.preventDefault();
    const updated = setTraineeId(traineeIdInput);
    setTraineeIdInput(updated);
    setActiveSession(null);
    setMessages([]);
    setKbData(null);
    loadInitialData();
    notify(`Active trainee: ${updated}`, 'info');
  }

  const profile = activeSession?.profile;
  const evaluation = activeSession?.evaluation_report;
  const recentSessions = dashboard?.recent_sessions || [];
  const filteredHistory = recentSessions.filter((s) =>
    historyFilter === 'all' ? true : s.status === historyFilter
  );

  return (
    <div className="app-layout">
      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`} id="sidebar">
        <div className="sidebar-brand">
          <div className="brand-logo">AI</div>
          <div className="brand-text">
            <h2>SupportCoach AI</h2>
            <span>Multi-Agent Coaching Suite</span>
          </div>
        </div>
        <nav className="sidebar-nav">
          <div className="nav-section-label">Workspace</div>
          <a href="/dashboard" className="nav-link">Dashboard</a>
          <a href="/session-config" className="nav-link">New Session Config</a>
          <a href="/live-console" className="nav-link">Live Support Console</a>
          <a href="/customer-simulator" className="nav-link active">Customer Simulator</a>
          <div className="nav-section-label">Knowledge &amp; Review</div>
          <a href="/add-product" className="nav-link">Add Product</a>
          <a href="/knowledge-base" className="nav-link">Knowledge Base (RAG)</a>
          <a href="/session-history" className="nav-link">Session History</a>
          <a href="/coaching-report" className="nav-link">Coaching Reports</a>
        </nav>
        <div className="sidebar-footer">
          <div className="api-status-box">
            <div className="api-status-row">
              <span><span className="status-dot live" /><span>API: {apiBaseDisplay}</span></span>
            </div>
            <button className="btn-mode-toggle" type="button" onClick={handleChangeApiUrl}>
              Change API URL
            </button>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="topbar-left">
            <button className="mobile-menu-btn" type="button" onClick={() => setSidebarOpen((v) => !v)}>
              ☰
            </button>
            <div>
              <h1 className="page-title">Customer Simulation Lab</h1>
              <p className="page-subtitle">Hands-on support training with dynamic AI customers</p>
            </div>
          </div>
          <div className="topbar-actions">
            {config && (
              <span className={`sim-mode-pill ${config.openai_configured ? 'openai' : 'demo'}`}>
                {config.openai_configured
                  ? `OpenAI Live · ${config.openai_model}`
                  : 'Demo Mode · No OpenAI Key'}
              </span>
            )}
            <form onSubmit={handleTraineeSwitch} style={{ display: 'flex', gap: '6px' }}>
              <input
                type="text"
                value={traineeIdInput}
                onChange={(e) => setTraineeIdInput(e.target.value)}
                aria-label="Trainee ID"
                style={{ width: '130px', padding: '6px 10px', fontSize: '0.8rem' }}
              />
              <button type="submit" className="btn btn-secondary btn-sm">Switch</button>
            </form>
          </div>
        </header>

        <div className="page-body">
          <div className="sim-header-bar">
            <div className="sim-tabs">
              <button
                type="button"
                className={`sim-tab-btn ${activeTab === 'configure' ? 'active' : ''}`}
                onClick={() => setActiveTab('configure')}
              >
                🎯 Practice Setup
              </button>
              <button
                type="button"
                className={`sim-tab-btn ${activeTab === 'chat' ? 'active' : ''}`}
                onClick={() => setActiveTab('chat')}
              >
                💬 Live Chat {activeSession ? `· ${activeSession.simulation_id}` : ''}
              </button>
              <button
                type="button"
                className={`sim-tab-btn ${activeTab === 'dashboard' ? 'active' : ''}`}
                onClick={() => {
                  setActiveTab('dashboard');
                  refreshDashboard();
                }}
              >
                📊 Progress &amp; Scores ({dashboard?.completed_simulations ?? 0})
              </button>
            </div>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={!config || isStarting}
              onClick={handleQuickRandom}
            >
              ⚡ Quick Random Drill
            </button>
          </div>

          {errorMsg && (
            <div className="alert-box alert-error" role="alert">
              <strong>Error:</strong> {errorMsg}
            </div>
          )}

          {/* TAB 1: VISUAL INTERACTIVE SETUP */}
          {activeTab === 'configure' && config && (
            <div className="setup-stack">
              <section className="card">
                <div className="card-header">
                  <h2 className="card-title">1. Choose Scenario</h2>
                  <span className="badge badge-info">{selectedScenario.replace(/_/g, ' ')}</span>
                </div>
                <div className="scenario-grid">
                  {config.scenarios.map((sc) => (
                    <button
                      type="button"
                      key={sc.key}
                      className={`visual-card ${selectedScenario === sc.key ? 'selected' : ''}`}
                      onClick={() => setSelectedScenario(sc.key)}
                    >
                      <div className="visual-card-top">
                        <span className="visual-icon">{SCENARIO_ICONS[sc.key] || '🎧'}</span>
                        <span className="badge badge-neutral">{sc.recommended_difficulty}</span>
                      </div>
                      <span className="visual-title">{sc.title}</span>
                      <span className="visual-tag">{sc.category}</span>
                    </button>
                  ))}
                </div>
              </section>

              <section className="card">
                <div className="card-header">
                  <h2 className="card-title">2. Customer Mood</h2>
                  <span className="badge badge-info">{selectedPersonality}</span>
                </div>
                <div className="personality-grid">
                  {config.personalities.map((p) => {
                    const meta = PERSONALITY_META[p.key] || { emoji: '🙂', vibe: '' };
                    return (
                      <button
                        type="button"
                        key={p.key}
                        className={`personality-card ${selectedPersonality === p.key ? 'selected' : ''}`}
                        onClick={() => setSelectedPersonality(p.key)}
                      >
                        <span className="personality-emoji">{meta.emoji}</span>
                        <div>
                          <div className="visual-title">{p.label}</div>
                          <div className="visual-tag">{meta.vibe}</div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </section>

              <section className="card">
                <div className="card-header">
                  <h2 className="card-title">3. Difficulty &amp; Product</h2>
                </div>
                <div className="difficulty-bar-group">
                  {config.difficulties.map((d) => {
                    const meta = DIFFICULTY_META[d.key] || { bars: 1, tag: '' };
                    return (
                      <button
                        type="button"
                        key={d.key}
                        className={`diff-card ${selectedDifficulty === d.key ? 'selected' : ''}`}
                        onClick={() => setSelectedDifficulty(d.key)}
                      >
                        <div>
                          <div className="visual-title">{d.label}</div>
                          <div className="visual-tag">{meta.tag}</div>
                        </div>
                        <div className="diff-bars" aria-hidden="true">
                          <span className={meta.bars >= 1 ? 'on' : ''} style={{ height: '6px' }} />
                          <span className={meta.bars >= 2 ? 'on' : ''} style={{ height: '12px' }} />
                          <span className={meta.bars >= 3 ? 'on' : ''} style={{ height: '18px' }} />
                        </div>
                      </button>
                    );
                  })}
                </div>

                <div className="launch-bar" style={{ marginTop: '14px' }}>
                  <div style={{ minWidth: '240px', flex: '1' }}>
                    <select
                      aria-label="Product selection"
                      value={selectedProduct}
                      onChange={(e) => setSelectedProduct(e.target.value)}
                    >
                      <option value="">Auto-match product to scenario</option>
                      {products.map((prod) => (
                        <option key={prod.product_id} value={prod.product_name}>
                          {prod.product_name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={isStarting}
                    onClick={() =>
                      launchSimulation(
                        selectedScenario,
                        selectedPersonality,
                        selectedDifficulty,
                        selectedProduct
                      )
                    }
                  >
                    {isStarting ? 'Starting...' : '▶ Start Simulation'}
                  </button>
                </div>
              </section>
            </div>
          )}

          {/* TAB 2: LIVE PRACTICE CHAT + PROFILE + KB + EVALUATION */}
          {activeTab === 'chat' && (
            !activeSession ? (
              <div className="card" style={{ textAlign: 'center', padding: '36px' }}>
                <h3 style={{ marginBottom: '10px' }}>No Active Simulation</h3>
                <div style={{ display: 'flex', justifyContent: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-primary" onClick={() => setActiveTab('configure')}>
                    Choose Scenario
                  </button>
                  <button type="button" className="btn btn-secondary" onClick={handleQuickRandom}>
                    ⚡ Quick Random Drill
                  </button>
                </div>
              </div>
            ) : (
              <div>
                {/* Post-Simulation Score & Feedback Card */}
                {evaluation && (
                  <section className="eval-card" aria-label="Simulation Feedback">
                    <div className="eval-header">
                      <div className="eval-score-badge">
                        <div className="eval-circle">
                          <span style={{ fontSize: '1.15rem' }}>{evaluation.score}</span>
                          <span style={{ fontSize: '0.68rem', opacity: 0.8 }}>{evaluation.grade}</span>
                        </div>
                        <div>
                          <h2 className="card-title">Simulation Complete — Performance Review</h2>
                          <p className="helper-text">{evaluation.summary}</p>
                        </div>
                      </div>
                      <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                        <span className={`sim-mode-pill ${evaluation.evaluation_mode === 'openai' ? 'openai' : 'demo'}`}>
                          {evaluation.evaluation_mode === 'openai' ? 'OpenAI Evaluation' : 'Demo Rubric Score'}
                        </span>
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => setActiveTab('configure')}>
                          New Drill
                        </button>
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setActiveTab('dashboard')}>
                          View Dashboard
                        </button>
                      </div>
                    </div>

                    <div className="eval-cols">
                      <div className="eval-box strengths">
                        <h4>✅ Strengths</h4>
                        <ul>
                          {evaluation.strengths.map((s, idx) => <li key={idx}>{s}</li>)}
                        </ul>
                      </div>
                      <div className="eval-box weaknesses">
                        <h4>⚠ Weaknesses</h4>
                        <ul>
                          {evaluation.weaknesses.map((w, idx) => <li key={idx}>{w}</li>)}
                        </ul>
                      </div>
                      <div className="eval-box suggestions">
                        <h4>💡 Next Improvements</h4>
                        <ul>
                          {evaluation.improvement_suggestions.map((tip, idx) => <li key={idx}>{tip}</li>)}
                        </ul>
                      </div>
                    </div>
                  </section>
                )}

                <div className="practice-grid">
                  {/* LEFT: Customer Profile + Dynamic Emotion */}
                  <aside className="side-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong style={{ fontSize: '0.9rem', color: 'var(--navy-900)' }}>Customer Card</strong>
                      <span className={`badge ${activeSession.status === 'active' ? 'badge-success' : 'badge-neutral'}`}>
                        {activeSession.status}
                      </span>
                    </div>

                    <div className="emotion-box">
                      <div className="emotion-top">
                        <span>
                          {emotionEmoji(activeSession.current_emotion)}{' '}
                          <strong style={{ textTransform: 'capitalize' }}>{activeSession.current_emotion}</strong>
                          {emotionDelta !== null && (
                            <span
                              style={{
                                marginLeft: '6px',
                                fontWeight: 700,
                                color: emotionDelta > 0 ? '#10b981' : '#ef4444'
                              }}
                            >
                              {emotionDelta > 0 ? `+${emotionDelta}` : emotionDelta}
                            </span>
                          )}
                        </span>
                        <strong>{activeSession.emotion_score}/100</strong>
                      </div>
                      <div className="emotion-meter-track">
                        <div
                          className="emotion-meter-fill"
                          style={{
                            width: `${activeSession.emotion_score}%`,
                            backgroundColor: emotionColor(activeSession.emotion_score)
                          }}
                        />
                      </div>
                      <div className="clue-chips">
                        {[1, 2, 3].map((step) => (
                          <span
                            key={step}
                            className={`clue-chip ${activeSession.revealed_stage >= step ? 'unlocked' : ''}`}
                          >
                            Clue {step}
                          </span>
                        ))}
                      </div>
                    </div>

                    {profile && (
                      <div>
                        <div className="profile-kv"><span>Name</span><strong>{profile.customer_name}</strong></div>
                        <div className="profile-kv"><span>ID</span><strong>{profile.customer_code}</strong></div>
                        <div className="profile-kv"><span>Order</span><strong>{profile.order_id}</strong></div>
                        <div className="profile-kv"><span>Product</span><strong>{profile.product_name}</strong></div>
                        <div className="profile-kv">
                          <span>Mode</span>
                          <strong style={{ textTransform: 'capitalize' }}>
                            {activeSession.personality} · {activeSession.difficulty}
                          </strong>
                        </div>
                      </div>
                    )}

                    {profile && (
                      <div>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          style={{ width: '100%' }}
                          onClick={() => setShowHistoryDrawer((v) => !v)}
                        >
                          {showHistoryDrawer ? 'Hide Prior History' : `Prior History (${(profile.previous_interaction_history || []).length})`}
                        </button>
                        {showHistoryDrawer && (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '8px' }}>
                            {(profile.previous_interaction_history || []).map((ev, idx) => (
                              <div
                                key={idx}
                                style={{ fontSize: '0.75rem', background: '#f8fafc', padding: '7px', borderRadius: '6px', border: '1px solid var(--border-color)' }}
                              >
                                <strong>{ev.channel}</strong> · {ev.summary}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                      {activeSession.status === 'active' ? (
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          disabled={isEnding}
                          onClick={handleEndSimulation}
                        >
                          {isEnding ? 'Scoring...' : 'End & Score'}
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => handleOpenOrContinue(activeSession.simulation_id, true)}
                        >
                          Continue Chat
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setActiveTab('configure')}
                      >
                        New
                      </button>
                    </div>
                  </aside>

                  {/* CENTER: Realistic Live Chat */}
                  <section className="sim-chat-panel">
                    <div className="panel-header">
                      <div>
                        <h3>{activeSession.scenario_title}</h3>
                        <span className="helper-text">
                          You = Support Agent · AI = Customer ({activeSession.llm_mode === 'demo' ? 'Demo Mode' : 'OpenAI'})
                        </span>
                      </div>
                      <span className="badge badge-neutral">{messages.length} msgs</span>
                    </div>

                    <div className="chat-messages">
                      {messages.map((m) => {
                        const isTrainee = m.sender === 'trainee';
                        return (
                          <div key={m.message_id} className={`chat-row ${isTrainee ? 'trainee' : 'customer'}`}>
                            <div className={`chat-avatar ${isTrainee ? 'trainee' : 'customer'}`}>
                              {isTrainee ? 'You' : 'C'}
                            </div>
                            <div className={`msg-bubble ${isTrainee ? 'msg-employee' : 'msg-customer'}`}>
                              <div>{m.message_text}</div>
                              <div className="msg-meta">
                                <span>
                                  {isTrainee
                                    ? 'Support Agent'
                                    : `${profile?.customer_name || 'Customer'}${m.emotion_state ? ` · ${m.emotion_state}` : ''}`}
                                </span>
                                <span>{formatTime(m.timestamp)}</span>
                              </div>
                            </div>
                          </div>
                        );
                      })}

                      {isTyping && (
                        <div className="typing-indicator" aria-live="polite">
                          <div className="typing-dots"><span /><span /><span /></div>
                          <span>{profile?.customer_name || 'Customer'} is typing...</span>
                        </div>
                      )}
                      <div ref={chatEndRef} />
                    </div>

                    <form className="chat-composer" onSubmit={handleSendMessage}>
                      <textarea
                        value={draftMessage}
                        onChange={(e) => setDraftMessage(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && !e.shiftKey) {
                            e.preventDefault();
                            handleSendMessage();
                          }
                        }}
                        disabled={activeSession.status !== 'active' || isTyping}
                        placeholder={
                          activeSession.status === 'active'
                            ? 'Reply as the support agent... (Enter to send)'
                            : 'Simulation ended — click Continue Chat to resume.'
                        }
                      />
                      <div className="composer-actions">
                        <span className="helper-text">Tip: Click any KB reply on the right to insert</span>
                        <button
                          type="submit"
                          className="btn btn-primary btn-sm"
                          disabled={activeSession.status !== 'active' || isTyping || !draftMessage.trim()}
                        >
                          {isTyping ? 'Sending...' : 'Send Reply'}
                        </button>
                      </div>
                    </form>
                  </section>

                  {/* RIGHT: Knowledge Base Assistant */}
                  <aside className="side-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong style={{ fontSize: '0.9rem', color: 'var(--navy-900)' }}>Knowledge Base Assist</strong>
                      <span className={`badge ${kbData?.rag_connected ? 'badge-success' : 'badge-info'}`}>
                        {kbData?.rag_connected ? 'RAG Live' : 'KB Assist'}
                      </span>
                    </div>

                    {!kbData ? (
                      <p className="helper-text">Loading suggestions...</p>
                    ) : (
                      <>
                        <div>
                          <div style={{ fontSize: '0.76rem', fontWeight: 700, color: 'var(--navy-900)', marginBottom: '6px' }}>
                            Quick Reply Suggestions
                          </div>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                            {(kbData.suggested_replies || []).map((reply, idx) => (
                              <button
                                type="button"
                                key={idx}
                                className="kb-suggestion-btn"
                                disabled={activeSession.status !== 'active'}
                                onClick={() => setDraftMessage(reply)}
                              >
                                <div>{reply}</div>
                                <span className="kb-insert-tag">↳ Insert into reply</span>
                              </button>
                            ))}
                          </div>
                        </div>

                        <div>
                          <div style={{ fontSize: '0.76rem', fontWeight: 700, color: 'var(--navy-900)', marginBottom: '4px' }}>
                            Action Checklist
                          </div>
                          <ol style={{ paddingLeft: '16px', fontSize: '0.76rem', color: 'var(--text-secondary)', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                            {(kbData.action_checklist || []).map((step, i) => <li key={i}>{step}</li>)}
                          </ol>
                        </div>

                        <div>
                          <div style={{ fontSize: '0.76rem', fontWeight: 700, color: 'var(--navy-900)', marginBottom: '4px' }}>
                            KB References ({(kbData.articles || []).length})
                          </div>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                            {(kbData.articles || []).map((art, i) => (
                              <div key={i} className="kb-item">
                                <div className="kb-item-title" style={{ fontSize: '0.76rem' }}>{art.title}</div>
                                <p className="kb-snippet" style={{ fontSize: '0.74rem' }}>{art.snippet}</p>
                              </div>
                            ))}
                          </div>
                        </div>
                      </>
                    )}
                  </aside>
                </div>
              </div>
            )
          )}

          {/* TAB 3: INTERACTIVE DASHBOARD & HISTORY */}
          {activeTab === 'dashboard' && dashboard && (
            <div>
              <div className="kpi-strip">
                <div className="kpi-tile">
                  <div className="kpi-tile-label">Completed Simulations</div>
                  <div className="kpi-tile-value">{dashboard.completed_simulations}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-tile-label">Average Score</div>
                  <div className="kpi-tile-value">{dashboard.average_score}/100</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-tile-label">Best Score</div>
                  <div className="kpi-tile-value">{dashboard.best_score}/100</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-tile-label">Mood Recovery Rate</div>
                  <div className="kpi-tile-value">{dashboard.emotion_recovery_rate}%</div>
                </div>
              </div>

              <div className="dash-two-col">
                <section className="card">
                  <div className="card-header">
                    <h2 className="card-title">Score Progress (Completed Drills)</h2>
                    <span className="badge badge-info">{dashboard.score_trend.length} scored</span>
                  </div>
                  {dashboard.score_trend.length === 0 ? (
                    <p className="helper-text" style={{ padding: '24px 0' }}>
                      End a simulation to see your score progression chart here.
                    </p>
                  ) : (
                    <div className="bar-chart">
                      {dashboard.score_trend.map((pt) => (
                        <div className="bar-col" key={pt.simulation_id} title={`${pt.label}: ${pt.score}/100`}>
                          <span className="bar-val">{pt.score}</span>
                          <div
                            className="bar-fill"
                            style={{
                              height: `${Math.max(12, pt.score)}%`,
                              backgroundColor: emotionColor(pt.score)
                            }}
                          />
                          <span className="bar-lbl">{pt.label}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                <section className="card">
                  <div className="card-header">
                    <h2 className="card-title">Scenario Breakdown</h2>
                  </div>
                  {dashboard.scenario_breakdown.length === 0 ? (
                    <p className="helper-text" style={{ padding: '24px 0' }}>No sessions recorded yet.</p>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {dashboard.scenario_breakdown.map((row) => (
                        <div
                          key={row.scenario_key}
                          style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 10px', background: '#f8fafc', borderRadius: '6px', fontSize: '0.82rem' }}
                        >
                          <span>{SCENARIO_ICONS[row.scenario_key] || '🎧'} <strong>{row.scenario_title}</strong></span>
                          <span className="helper-text">
                            {row.completed}/{row.count} done · {row.avg_score !== null ? `Avg ${row.avg_score}` : 'In progress'}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              </div>

              <section className="card">
                <div className="card-header">
                  <h2 className="card-title">Simulation History</h2>
                  <div style={{ display: 'flex', gap: '6px' }}>
                    {['all', 'completed', 'active'].map((f) => (
                      <button
                        type="button"
                        key={f}
                        className={`btn btn-sm ${historyFilter === f ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setHistoryFilter(f)}
                        style={{ textTransform: 'capitalize' }}
                      >
                        {f}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="table-responsive">
                  <table>
                    <thead>
                      <tr>
                        <th>ID</th>
                        <th>Scenario</th>
                        <th>Mood · Diff</th>
                        <th>Score</th>
                        <th>Status</th>
                        <th>Date</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredHistory.length === 0 ? (
                        <tr>
                          <td colSpan="7">No sessions match this filter.</td>
                        </tr>
                      ) : (
                        filteredHistory.map((s) => (
                          <tr key={s.simulation_id}>
                            <td><strong>{s.simulation_id}</strong></td>
                            <td>{SCENARIO_ICONS[s.scenario_key] || '🎧'} {s.scenario_title}</td>
                            <td style={{ textTransform: 'capitalize' }}>{s.personality} · {s.difficulty}</td>
                            <td>
                              {s.evaluation_report
                                ? <strong>{s.evaluation_report.score}/100 ({s.evaluation_report.grade})</strong>
                                : '—'}
                            </td>
                            <td>
                              <span className={`badge ${s.status === 'active' ? 'badge-success' : 'badge-neutral'}`}>
                                {s.status}
                              </span>
                            </td>
                            <td>{formatDate(s.created_at)}</td>
                            <td style={{ display: 'flex', gap: '6px' }}>
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                onClick={() => handleOpenOrContinue(s.simulation_id, s.status !== 'completed')}
                              >
                                {s.status === 'completed' ? 'Review' : 'Continue'}
                              </button>
                              {s.status === 'completed' && (
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  onClick={() => handleOpenOrContinue(s.simulation_id, true)}
                                >
                                  Resume
                                </button>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          )}
        </div>
      </main>

      {toast && (
        <div className="toast-container">
          <div className={`toast ${toast.type}`}>{toast.text}</div>
        </div>
      )}
    </div>
  );
}
