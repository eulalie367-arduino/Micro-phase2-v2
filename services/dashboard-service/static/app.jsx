/* Acropolis Dashboard - React SPA */

const { useState, useEffect, useCallback } = React;

const API_BASE = '/api';

// --- Navigation Bar ---
function Navbar({ currentPage }) {
    const links = [
        { id: 'dashboard', label: 'Dashboard', icon: '\u25A3' },
        { id: 'telemetry', label: 'Telemetry', icon: '\u25A3' },
        { id: 'log-viewer', label: 'Log Viewer', icon: '\u25A3' },
        { id: 'commands', label: 'Commands', icon: '\u25A3' },
        { id: 'devices', label: 'Devices', icon: '\u25A3' },
    ];

    return (
        <nav className="navbar">
            <a href="#dashboard" className="navbar-brand" data-nav="dashboard">
                Acropolis
            </a>
            <ul className="navbar-links">
                {links.map(link => (
                    <li key={link.id}>
                        <a
                            href={'#' + link.id}
                            className={currentPage === link.id ? 'active' : ''}
                            data-nav={link.id}
                        >
                            {link.label}
                        </a>
                    </li>
                ))}
            </ul>
        </nav>
    );
}

// --- Dashboard Page ---
function DashboardPage() {
    const [stats, setStats] = useState({ commands: 0, telemetry: 0, devices: 0, logs: 0 });
    const [health, setHealth] = useState(null);
    const [ledStatus, setLedStatus] = useState(null);
    const [ledFeedback, setLedFeedback] = useState(null);
    const [recentTelemetry, setRecentTelemetry] = useState([]);
    const [statsLoaded, setStatsLoaded] = useState(false);

    const loadStats = useCallback(() => {
        Promise.all([
            fetch(API_BASE + '/commands').then(r => r.json()),
            fetch(API_BASE + '/telemetry').then(r => r.json()),
            fetch(API_BASE + '/devices').then(r => r.json()),
            fetch(API_BASE + '/logs').then(r => r.json()),
            fetch(API_BASE + '/health').then(r => r.json()),
        ]).then(([cmds, tel, devs, logs, h]) => {
            setStats({
                commands: cmds.length,
                telemetry: tel.length,
                devices: devs.length,
                logs: logs.length,
            });
            setRecentTelemetry(tel.slice(0, 5));
            setHealth(h);
            setStatsLoaded(true);
        }).catch(err => console.error('Failed to load dashboard stats:', err));
    }, []);

    useEffect(() => { loadStats(); }, [loadStats]);

    const toggleLED = () => {
        const newState = ledStatus === 'on' ? 'off' : 'on';
        const payload = JSON.stringify({ state: newState });
        setLedFeedback(null);
        fetch(API_BASE + '/commands', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ subject: 'command.led', payload: payload }),
        })
        .then(r => {
            if (!r.ok) throw new Error('Failed to send LED command');
            return r.json();
        })
        .then(result => {
            setLedStatus(newState);
            setLedFeedback({ type: 'success', message: 'LED command sent successfully (ID: ' + result.id + ')' });
            loadStats();
            setTimeout(() => setLedFeedback(null), 4000);
        })
        .catch(err => {
            console.error('LED toggle error:', err);
            setLedFeedback({ type: 'error', message: 'Failed to send LED command: ' + err.message });
            setTimeout(() => setLedFeedback(null), 4000);
        });
    };

    return (
        <div className="main-content">
            <div className="page-header">
                <h1>Dashboard</h1>
                <p>System overview for Project Acropolis</p>
            </div>
            <div className="stats-grid">
                <div className="stat-card">
                    <div className="stat-value">{stats.commands}</div>
                    <div className="stat-label">Commands</div>
                </div>
                <div className="stat-card">
                    <div className="stat-value">{stats.telemetry}</div>
                    <div className="stat-label">Telemetry</div>
                </div>
                <div className="stat-card">
                    <div className="stat-value">{stats.devices}</div>
                    <div className="stat-label">Devices</div>
                </div>
                <div className="stat-card">
                    <div className="stat-value">{stats.logs}</div>
                    <div className="stat-label">Log Entries</div>
                </div>
            </div>
            <div className="card">
                <h2>Quick Controls</h2>
                <div style={{display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap'}}>
                    <button className="btn btn-primary" id="toggle-led-btn" onClick={toggleLED}>
                        Toggle LED {ledStatus === 'on' ? 'OFF' : 'ON'}
                    </button>
                    {ledStatus && (
                        <span className={"badge " + (ledStatus === 'on' ? 'badge-online' : 'badge-offline')}>
                            LED: {ledStatus.toUpperCase()}
                        </span>
                    )}
                </div>
                {ledFeedback && (
                    <div className={"led-feedback led-feedback-" + ledFeedback.type} style={{marginTop: '12px'}}>
                        {ledFeedback.message}
                    </div>
                )}
            </div>
            <div className="card">
                <h2>System Health</h2>
                {health ? (
                    <div>
                        <p>Status: <span className={"badge " + (health.status === 'ok' ? 'badge-online' : 'badge-offline')}>{health.status}</span></p>
                        <p style={{marginTop: '8px'}}>Database: <span className={"badge " + (health.database === 'connected' ? 'badge-online' : 'badge-offline')}>{health.database}</span></p>
                    </div>
                ) : <p>Loading...</p>}
            </div>
            <div className="card">
                <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                    <h2>Recent Telemetry</h2>
                    <a href="#telemetry" style={{color: '#4fc3f7', textDecoration: 'none', fontSize: '14px'}}>View All &rarr;</a>
                </div>
                {!statsLoaded ? (
                    <p>Loading...</p>
                ) : recentTelemetry.length === 0 ? (
                    <div className="empty-state" data-testid="telemetry-empty-state">
                        <p>No telemetry data received yet.</p>
                        <p style={{marginTop: '8px', fontSize: '14px', color: '#90a4ae'}}>
                            Telemetry messages will appear here once devices begin publishing to NATS.
                        </p>
                    </div>
                ) : (
                    <table className="data-table">
                        <thead>
                            <tr>
                                <th>Subject</th>
                                <th>Payload</th>
                                <th>Source</th>
                                <th>Timestamp</th>
                            </tr>
                        </thead>
                        <tbody>
                            {recentTelemetry.map(t => (
                                <tr key={t.id}>
                                    <td><span className="badge badge-info">{t.subject}</span></td>
                                    <td><code>{t.payload && t.payload.length > 60 ? t.payload.substring(0, 60) + '...' : t.payload}</code></td>
                                    <td>{t.source}</td>
                                    <td>{t.timestamp}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                )}
            </div>
        </div>
    );
}

// --- Telemetry Detail Modal ---
function TelemetryDetailModal({ entry, onClose }) {
    if (!entry) return null;

    // Try to pretty-print JSON payload
    let formattedPayload = entry.payload;
    try {
        formattedPayload = JSON.stringify(JSON.parse(entry.payload), null, 2);
    } catch (e) {
        // Not JSON, use raw string
    }

    // Close on overlay click
    const handleOverlayClick = (e) => {
        if (e.target === e.currentTarget) onClose();
    };

    // Close on Escape key
    useEffect(() => {
        const handleKey = (e) => { if (e.key === 'Escape') onClose(); };
        window.addEventListener('keydown', handleKey);
        return () => window.removeEventListener('keydown', handleKey);
    }, [onClose]);

    return (
        <div className="modal-overlay" onClick={handleOverlayClick}>
            <div className="modal" role="dialog" aria-label="Telemetry Detail">
                <div className="modal-header">
                    <h2>Telemetry Detail #{entry.id}</h2>
                    <button className="modal-close" onClick={onClose} aria-label="Close">&times;</button>
                </div>
                <div className="detail-row">
                    <div className="detail-label">Subject</div>
                    <div className="detail-value">
                        <span className="badge badge-info">{entry.subject}</span>
                    </div>
                </div>
                <div className="detail-row">
                    <div className="detail-label">Payload</div>
                    <div className="detail-value">
                        <code>{formattedPayload}</code>
                    </div>
                </div>
                <div className="detail-row">
                    <div className="detail-label">Source</div>
                    <div className="detail-value">{entry.source}</div>
                </div>
                <div className="detail-row">
                    <div className="detail-label">Timestamp</div>
                    <div className="detail-value">{entry.timestamp}</div>
                </div>
            </div>
        </div>
    );
}

// --- WebSocket Hook for Real-time Telemetry ---
function useTelemetryWebSocket(onMessage) {
    const [wsStatus, setWsStatus] = useState('disconnected');
    const wsRef = React.useRef(null);
    const reconnectRef = React.useRef(null);

    useEffect(() => {
        let cancelled = false;

        function connectWs() {
            if (cancelled) return;

            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const wsUrl = protocol + '//' + window.location.host + '/ws/telemetry';
            const ws = new WebSocket(wsUrl);
            wsRef.current = ws;

            ws.onopen = () => {
                if (!cancelled) setWsStatus('connected');
                // Send periodic keepalive pings
                reconnectRef.current = setInterval(() => {
                    if (ws.readyState === WebSocket.OPEN) {
                        ws.send('ping');
                    }
                }, 30000);
            };

            ws.onmessage = (event) => {
                if (event.data === 'pong') return;
                try {
                    const data = JSON.parse(event.data);
                    if (data.type === 'telemetry') {
                        onMessage(data);
                    }
                } catch (e) {
                    console.error('WebSocket parse error:', e);
                }
            };

            ws.onclose = () => {
                if (!cancelled) {
                    setWsStatus('disconnected');
                    if (reconnectRef.current) clearInterval(reconnectRef.current);
                    // Auto-reconnect after 3 seconds
                    setTimeout(connectWs, 3000);
                }
            };

            ws.onerror = () => {
                if (!cancelled) setWsStatus('error');
            };
        }

        connectWs();

        return () => {
            cancelled = true;
            if (reconnectRef.current) clearInterval(reconnectRef.current);
            if (wsRef.current) {
                wsRef.current.onclose = null; // prevent reconnect on cleanup
                wsRef.current.close();
            }
        };
    }, []); // onMessage is stable via useCallback

    return wsStatus;
}

// --- Telemetry Page ---
function TelemetryPage() {
    const [telemetry, setTelemetry] = useState([]);
    const [selectedEntry, setSelectedEntry] = useState(null);

    const loadTelemetry = useCallback(() => {
        fetch(API_BASE + '/telemetry').then(r => r.json()).then(setTelemetry).catch(console.error);
    }, []);

    // Load initial data from REST API
    useEffect(() => { loadTelemetry(); }, [loadTelemetry]);

    // Handle real-time WebSocket messages - prepend new entries
    const handleWsMessage = useCallback((data) => {
        setTelemetry(prev => {
            // Avoid duplicates by checking ID
            if (data.id && prev.some(t => t.id === data.id)) return prev;
            return [data, ...prev];
        });
    }, []);

    const wsStatus = useTelemetryWebSocket(handleWsMessage);

    return (
        <div className="main-content">
            <div className="page-header">
                <h1>Telemetry</h1>
                <p>Real-time telemetry data from NATS subscriptions</p>
            </div>
            <div className="card">
                <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                    <h2>Telemetry Messages ({telemetry.length})</h2>
                    <div style={{display: 'flex', gap: '8px', alignItems: 'center'}}>
                        <span className={"badge " + (wsStatus === 'connected' ? 'badge-online' : 'badge-offline')} data-testid="ws-status">
                            WS: {wsStatus}
                        </span>
                        <button className="btn btn-primary btn-sm" onClick={loadTelemetry}>Refresh</button>
                    </div>
                </div>
                {telemetry.length === 0 ? (
                    <div className="empty-state"><p>No telemetry data received yet</p></div>
                ) : (
                    <table className="data-table">
                        <thead>
                            <tr>
                                <th>ID</th>
                                <th>Subject</th>
                                <th>Payload</th>
                                <th>Source</th>
                                <th>Timestamp</th>
                            </tr>
                        </thead>
                        <tbody>
                            {telemetry.map(t => (
                                <tr key={t.id} className="clickable" onClick={() => setSelectedEntry(t)} title="Click to view details">
                                    <td>{t.id}</td>
                                    <td><span className="badge badge-info">{t.subject}</span></td>
                                    <td><code>{t.payload}</code></td>
                                    <td>{t.source}</td>
                                    <td>{t.timestamp}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                )}
            </div>
            {selectedEntry && (
                <TelemetryDetailModal entry={selectedEntry} onClose={() => setSelectedEntry(null)} />
            )}
        </div>
    );
}

// --- Log Viewer Page ---
function LogViewerPage() {
    const [logs, setLogs] = useState([]);
    const [natsMessages, setNatsMessages] = useState([]);
    const [newLog, setNewLog] = useState({ level: 'INFO', message: '' });

    const loadLogs = useCallback(() => {
        fetch(API_BASE + '/logs').then(r => r.json()).then(setLogs).catch(console.error);
    }, []);

    const loadNatsMessages = useCallback(() => {
        fetch(API_BASE + '/nats-messages').then(r => r.json()).then(setNatsMessages).catch(console.error);
    }, []);

    useEffect(() => { loadLogs(); loadNatsMessages(); }, [loadLogs, loadNatsMessages]);

    // Auto-refresh NATS messages every 5 seconds
    useEffect(() => {
        const interval = setInterval(loadNatsMessages, 5000);
        return () => clearInterval(interval);
    }, [loadNatsMessages]);

    const addLog = () => {
        if (!newLog.message.trim()) return;
        fetch(API_BASE + '/logs', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(newLog),
        }).then(r => r.json()).then(() => {
            setNewLog({ level: 'INFO', message: '' });
            loadLogs();
        }).catch(console.error);
    };

    return (
        <div className="main-content">
            <div className="page-header">
                <h1>Log Viewer</h1>
                <p>System-wide NATS message logs</p>
            </div>
            <div className="card">
                <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                    <h2>NATS Messages ({natsMessages.length})</h2>
                    <button className="btn btn-primary btn-sm" onClick={loadNatsMessages}>Refresh</button>
                </div>
                {natsMessages.length === 0 ? (
                    <div className="empty-state"><p>No NATS messages yet</p></div>
                ) : (
                    <table className="data-table">
                        <thead>
                            <tr>
                                <th>Type</th>
                                <th>Subject</th>
                                <th>Payload</th>
                                <th>Source</th>
                                <th>Timestamp</th>
                            </tr>
                        </thead>
                        <tbody>
                            {natsMessages.map((msg, idx) => (
                                <tr key={idx}>
                                    <td><span className={"badge badge-" + msg.type}>{msg.type}</span></td>
                                    <td><span className="badge badge-info">{msg.subject}</span></td>
                                    <td><code>{msg.payload && msg.payload.length > 80 ? msg.payload.substring(0, 80) + '...' : msg.payload}</code></td>
                                    <td>{msg.source}</td>
                                    <td>{msg.timestamp}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                )}
            </div>
            <div className="card">
                <h2>Add Log Entry</h2>
                <div className="form-row">
                    <div className="form-group" style={{flex: '0 0 120px'}}>
                        <label>Level</label>
                        <select className="form-select" value={newLog.level} onChange={e => setNewLog({...newLog, level: e.target.value})}>
                            <option value="DEBUG">DEBUG</option>
                            <option value="INFO">INFO</option>
                            <option value="WARN">WARN</option>
                            <option value="ERROR">ERROR</option>
                        </select>
                    </div>
                    <div className="form-group">
                        <label>Message</label>
                        <input className="form-input" value={newLog.message} onChange={e => setNewLog({...newLog, message: e.target.value})} placeholder="Enter log message..." />
                    </div>
                    <div className="form-group" style={{flex: '0 0 auto'}}>
                        <label>&nbsp;</label>
                        <button className="btn btn-primary" onClick={addLog}>Add Log</button>
                    </div>
                </div>
            </div>
            <div className="card">
                <h2>Log Entries ({logs.length})</h2>
                {logs.length === 0 ? (
                    <div className="empty-state"><p>No log entries yet</p></div>
                ) : (
                    logs.map(log => (
                        <div key={log.id} className="log-entry">
                            <span className="log-time">{log.timestamp}</span>
                            <span className={"log-level log-level-" + log.level}>[{log.level}]</span>
                            <span>{log.message}</span>
                        </div>
                    ))
                )}
            </div>
        </div>
    );
}

// --- Commands Page ---
function CommandsPage() {
    const [commands, setCommands] = useState([]);
    const [newCmd, setNewCmd] = useState({ subject: '', payload: '' });

    const loadCommands = useCallback(() => {
        fetch(API_BASE + '/commands').then(r => r.json()).then(setCommands).catch(console.error);
    }, []);

    useEffect(() => { loadCommands(); }, [loadCommands]);

    const sendCommand = () => {
        if (!newCmd.subject.trim() || !newCmd.payload.trim()) return;
        fetch(API_BASE + '/commands', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(newCmd),
        }).then(r => r.json()).then(() => {
            setNewCmd({ subject: '', payload: '' });
            loadCommands();
        }).catch(console.error);
    };

    const deleteCommand = (id) => {
        fetch(API_BASE + '/commands/' + id, { method: 'DELETE' })
            .then(() => loadCommands())
            .catch(console.error);
    };

    const clearHistory = () => {
        if (!window.confirm('Are you sure you want to clear all command history? This cannot be undone.')) return;
        fetch(API_BASE + '/commands', { method: 'DELETE' })
            .then(r => r.json())
            .then(() => loadCommands())
            .catch(console.error);
    };

    return (
        <div className="main-content">
            <div className="page-header">
                <h1>Commands</h1>
                <p>Send control commands to ESP32 nodes via NATS</p>
            </div>
            <div className="card">
                <h2>Send Command</h2>
                <div className="form-row">
                    <div className="form-group">
                        <label>Subject</label>
                        <input className="form-input" value={newCmd.subject} onChange={e => setNewCmd({...newCmd, subject: e.target.value})} placeholder="e.g. command.led_on" />
                    </div>
                    <div className="form-group">
                        <label>Payload</label>
                        <input className="form-input" value={newCmd.payload} onChange={e => setNewCmd({...newCmd, payload: e.target.value})} placeholder='e.g. {"state": "on"}' />
                    </div>
                    <div className="form-group" style={{flex: '0 0 auto'}}>
                        <label>&nbsp;</label>
                        <button className="btn btn-primary" onClick={sendCommand}>Send</button>
                    </div>
                </div>
            </div>
            <div className="card">
                <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                    <h2>Command History ({commands.length})</h2>
                    {commands.length > 0 && (
                        <button className="btn btn-danger btn-sm" onClick={clearHistory}>Clear History</button>
                    )}
                </div>
                {commands.length === 0 ? (
                    <div className="empty-state"><p>No commands sent yet</p></div>
                ) : (
                    <table className="data-table">
                        <thead>
                            <tr>
                                <th>ID</th>
                                <th>Subject</th>
                                <th>Payload</th>
                                <th>Status</th>
                                <th>Created</th>
                                <th>Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            {commands.map(cmd => (
                                <tr key={cmd.id}>
                                    <td>{cmd.id}</td>
                                    <td>{cmd.subject}</td>
                                    <td>{cmd.payload}</td>
                                    <td><span className={"badge badge-" + cmd.status}>{cmd.status}</span></td>
                                    <td>{cmd.created_at}</td>
                                    <td><button className="btn btn-danger btn-sm" onClick={() => deleteCommand(cmd.id)}>Delete</button></td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                )}
            </div>
        </div>
    );
}

// --- Devices Page ---
function DevicesPage() {
    const [devices, setDevices] = useState([]);
    const [newDevice, setNewDevice] = useState({ name: '', type: '', status: 'offline' });
    const [feedback, setFeedback] = useState(null);
    const [editingDevice, setEditingDevice] = useState(null);

    const loadDevices = useCallback(() => {
        fetch(API_BASE + '/devices').then(r => r.json()).then(setDevices).catch(console.error);
    }, []);

    useEffect(() => { loadDevices(); }, [loadDevices]);

    const showFeedback = (type, message) => {
        setFeedback({ type, message });
        setTimeout(() => setFeedback(null), 5000);
    };

    const addDevice = () => {
        if (!newDevice.name.trim() || !newDevice.type.trim()) return;
        setFeedback(null);
        fetch(API_BASE + '/devices', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(newDevice),
        }).then(r => {
            if (!r.ok) throw new Error('Failed to register device');
            return r.json();
        }).then(result => {
            showFeedback('success', 'Device "' + newDevice.name + '" registered successfully (ID: ' + result.id + ')');
            setNewDevice({ name: '', type: '', status: 'offline' });
            loadDevices();
        }).catch(err => {
            showFeedback('error', 'Failed to register device: ' + err.message);
        });
    };

    const startEdit = (dev) => {
        setEditingDevice({ id: dev.id, name: dev.name, type: dev.type, status: dev.status });
    };

    const cancelEdit = () => {
        setEditingDevice(null);
    };

    const saveEdit = () => {
        if (!editingDevice || !editingDevice.name.trim() || !editingDevice.type.trim()) return;
        fetch(API_BASE + '/devices/' + editingDevice.id, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: editingDevice.name, type: editingDevice.type, status: editingDevice.status }),
        }).then(r => {
            if (!r.ok) throw new Error('Failed to update device');
            return r.json();
        }).then(() => {
            showFeedback('success', 'Device "' + editingDevice.name + '" updated successfully');
            setEditingDevice(null);
            loadDevices();
        }).catch(err => {
            showFeedback('error', 'Failed to update device: ' + err.message);
        });
    };

    const deleteDevice = (id, name) => {
        if (!window.confirm('Are you sure you want to delete device "' + name + '"?')) return;
        fetch(API_BASE + '/devices/' + id, { method: 'DELETE' })
            .then(r => {
                if (!r.ok) throw new Error('Failed to delete device');
                showFeedback('success', 'Device "' + name + '" deleted');
                loadDevices();
            })
            .catch(err => showFeedback('error', 'Failed to delete device: ' + err.message));
    };

    return (
        <div className="main-content">
            <div className="page-header">
                <h1>Devices</h1>
                <p>Connected edge computing devices</p>
            </div>
            <div className="card">
                <h2>Register Device</h2>
                <div className="form-row">
                    <div className="form-group">
                        <label>Name</label>
                        <input className="form-input" value={newDevice.name} onChange={e => setNewDevice({...newDevice, name: e.target.value})} placeholder="e.g. ESP32-Node-1" />
                    </div>
                    <div className="form-group">
                        <label>Type</label>
                        <input className="form-input" value={newDevice.type} onChange={e => setNewDevice({...newDevice, type: e.target.value})} placeholder="e.g. ESP32-S3" />
                    </div>
                    <div className="form-group" style={{flex: '0 0 120px'}}>
                        <label>Status</label>
                        <select className="form-select" value={newDevice.status} onChange={e => setNewDevice({...newDevice, status: e.target.value})}>
                            <option value="online">Online</option>
                            <option value="offline">Offline</option>
                        </select>
                    </div>
                    <div className="form-group" style={{flex: '0 0 auto'}}>
                        <label>&nbsp;</label>
                        <button className="btn btn-primary" onClick={addDevice}>Add</button>
                    </div>
                </div>
                {feedback && (
                    <div className={"led-feedback led-feedback-" + feedback.type} style={{marginTop: '12px'}} data-testid="device-feedback">
                        {feedback.message}
                    </div>
                )}
            </div>
            <div className="card">
                <h2>Device List ({devices.length})</h2>
                {devices.length === 0 ? (
                    <div className="empty-state"><p>No devices registered</p></div>
                ) : (
                    <table className="data-table">
                        <thead>
                            <tr>
                                <th>ID</th>
                                <th>Name</th>
                                <th>Type</th>
                                <th>Status</th>
                                <th>Last Seen</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            {devices.map(dev => (
                                editingDevice && editingDevice.id === dev.id ? (
                                    <tr key={dev.id} className="editing-row">
                                        <td>{dev.id}</td>
                                        <td><input className="form-input form-input-sm" value={editingDevice.name} onChange={e => setEditingDevice({...editingDevice, name: e.target.value})} /></td>
                                        <td><input className="form-input form-input-sm" value={editingDevice.type} onChange={e => setEditingDevice({...editingDevice, type: e.target.value})} /></td>
                                        <td>
                                            <select className="form-select form-input-sm" value={editingDevice.status} onChange={e => setEditingDevice({...editingDevice, status: e.target.value})}>
                                                <option value="online">Online</option>
                                                <option value="offline">Offline</option>
                                            </select>
                                        </td>
                                        <td>{dev.last_seen}</td>
                                        <td>
                                            <button className="btn btn-primary btn-sm" onClick={saveEdit}>Save</button>
                                            {' '}
                                            <button className="btn btn-sm" onClick={cancelEdit} style={{background: '#546e7a', color: 'white'}}>Cancel</button>
                                        </td>
                                    </tr>
                                ) : (
                                    <tr key={dev.id}>
                                        <td>{dev.id}</td>
                                        <td>{dev.name}</td>
                                        <td>{dev.type}</td>
                                        <td><span className={"badge badge-" + dev.status}>{dev.status}</span></td>
                                        <td>{dev.last_seen}</td>
                                        <td>
                                            <button className="btn btn-primary btn-sm" onClick={() => startEdit(dev)}>Edit</button>
                                            {' '}
                                            <button className="btn btn-danger btn-sm" onClick={() => deleteDevice(dev.id, dev.name)}>Delete</button>
                                        </td>
                                    </tr>
                                )
                            ))}
                        </tbody>
                    </table>
                )}
            </div>
        </div>
    );
}

// --- Footer ---
function Footer() {
    const currentYear = new Date().getFullYear();
    return (
        <footer className="footer">
            <div className="footer-content">
                <div className="footer-brand">
                    <a href="#dashboard" className="footer-logo">Acropolis</a>
                    <span className="footer-tagline">Distributed AI Mesh for Edge Computing</span>
                </div>
                <div className="footer-links">
                    <a href="#dashboard">Dashboard</a>
                    <a href="#telemetry">Telemetry</a>
                    <a href="#commands">Commands</a>
                    <a href="#devices">Devices</a>
                    <a href="#log-viewer">Log Viewer</a>
                </div>
                <div className="footer-meta">
                    <span>&copy; {currentYear} Project Acropolis</span>
                    <span className="footer-separator">|</span>
                    <a href="https://github.com/project-acropolis" target="_blank" rel="noopener noreferrer">GitHub</a>
                    <span className="footer-separator">|</span>
                    <span>v2.0</span>
                </div>
            </div>
        </footer>
    );
}

// --- 404 Not Found Page ---
function NotFoundPage({ pageName }) {
    return (
        <div className="main-content">
            <div className="page-header">
                <h1>404 - Page Not Found</h1>
                <p>The page you are looking for does not exist.</p>
            </div>
            <div className="card">
                <div className="empty-state">
                    <p>The route <strong>"{pageName}"</strong> could not be found.</p>
                    <p style={{marginTop: '16px'}}>
                        <a href="#dashboard" style={{color: '#4fc3f7', textDecoration: 'underline', cursor: 'pointer'}}>
                            Return to Dashboard
                        </a>
                    </p>
                </div>
            </div>
        </div>
    );
}

// --- App Root ---
const VALID_PAGES = ['dashboard', 'telemetry', 'log-viewer', 'commands', 'devices'];

// Map URL paths to page IDs for direct URL access (e.g., /logs -> log-viewer)
const PATH_TO_PAGE = {
    '/': 'dashboard',
    '/dashboard': 'dashboard',
    '/telemetry': 'telemetry',
    '/logs': 'log-viewer',
    '/log-viewer': 'log-viewer',
    '/commands': 'commands',
    '/devices': 'devices',
};

// Page title mapping
const PAGE_TITLES = {
    'dashboard': 'Dashboard - Acropolis',
    'telemetry': 'Telemetry - Acropolis',
    'log-viewer': 'Log Viewer - Acropolis',
    'commands': 'Commands - Acropolis',
    'devices': 'Devices - Acropolis',
};

function App() {
    const getPageFromUrl = () => {
        // First check hash (takes priority for SPA navigation)
        const hash = window.location.hash.replace('#', '');
        if (hash) return hash;
        // Then check pathname for direct URL access
        const path = window.location.pathname;
        if (path && path !== '/' && PATH_TO_PAGE[path]) {
            // Set hash to match so subsequent navigation works correctly
            window.location.hash = PATH_TO_PAGE[path];
            return PATH_TO_PAGE[path];
        }
        return 'dashboard';
    };

    const [currentPage, setCurrentPage] = useState(getPageFromUrl);

    // Update document title when page changes
    useEffect(() => {
        document.title = PAGE_TITLES[currentPage] || (currentPage + ' - Acropolis');
    }, [currentPage]);

    useEffect(() => {
        const handleHashChange = () => setCurrentPage(getPageFromUrl());
        window.addEventListener('hashchange', handleHashChange);
        return () => window.removeEventListener('hashchange', handleHashChange);
    }, []);

    const renderPage = () => {
        switch (currentPage) {
            case 'dashboard': return <DashboardPage />;
            case 'telemetry': return <TelemetryPage />;
            case 'log-viewer': return <LogViewerPage />;
            case 'commands': return <CommandsPage />;
            case 'devices': return <DevicesPage />;
            default: return <NotFoundPage pageName={currentPage} />;
        }
    };

    return (
        <div className="app-wrapper">
            <Navbar currentPage={currentPage} />
            <div className="app-body">
                {renderPage()}
            </div>
            <Footer />
        </div>
    );
}

ReactDOM.createRoot(document.getElementById('root')).render(<App />);
