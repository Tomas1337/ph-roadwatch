import { useEffect, useMemo, useState } from 'react';
import { MapContainer, Marker, Popup, TileLayer, useMap } from 'react-leaflet';
import L from 'leaflet';
import {
  CheckCircle2,
  CircleAlert,
  Download,
  FileVideo,
  MapPinned,
  Play,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000';

const severityColors = {
  minor: '#3f8f5b',
  moderate: '#d6a11d',
  severe: '#d95f30',
  critical: '#b91c1c',
};

function markerIcon(severity) {
  const color = severityColors[severity] || '#334155';
  return L.divIcon({
    className: 'road-marker',
    html: `<span style="background:${color}"></span>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
  });
}

function FitToAnomalies({ anomalies }) {
  const map = useMap();

  useEffect(() => {
    if (anomalies.length === 0) return;
    const bounds = L.latLngBounds(anomalies.map((item) => [item.lat, item.lon]));
    map.fitBounds(bounds.pad(0.25), { maxZoom: 15 });
  }, [anomalies, map]);

  return null;
}

function StatusPill({ children, tone = 'neutral' }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

function App() {
  const [uploads, setUploads] = useState([]);
  const [anomalies, setAnomalies] = useState([]);
  const [selected, setSelected] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [processingId, setProcessingId] = useState(null);
  const [message, setMessage] = useState('');
  const [form, setForm] = useState({
    city: 'Manila',
    road_name: 'Example Avenue',
    source_url: '',
    route_start_lat: '14.5995',
    route_start_lon: '120.9842',
    route_end_lat: '14.6055',
    route_end_lon: '120.9902',
    consent_accepted: false,
  });
  const [file, setFile] = useState(null);

  const approvedIds = useMemo(
    () => anomalies.filter((item) => item.review_status === 'approved').map((item) => item.id),
    [anomalies],
  );

  async function fetchJson(path, options) {
    const response = await fetch(`${API_BASE}${path}`, options);
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || body.error || `Request failed: ${response.status}`);
    }
    return response.json();
  }

  async function refresh() {
    const [uploadData, anomalyData] = await Promise.all([
      fetchJson('/uploads'),
      fetchJson('/anomalies'),
    ]);
    setUploads(uploadData.uploads);
    setAnomalies(anomalyData.anomalies);
    if (selected) {
      const fresh = anomalyData.anomalies.find((item) => item.id === selected.id);
      setSelected(fresh || null);
    }
  }

  useEffect(() => {
    refresh().catch((error) => setMessage(error.message));
  }, []);

  useEffect(() => {
    if (!selected) {
      setSelectedDetail(null);
      return;
    }
    fetchJson(`/anomalies/${selected.id}`)
      .then(setSelectedDetail)
      .catch((error) => setMessage(error.message));
  }, [selected?.id]);

  async function submitUpload(event) {
    event.preventDefault();
    if (!file) {
      setMessage('Choose a dashcam video first.');
      return;
    }
    if (!form.consent_accepted) {
      setMessage('Consent is required before processing footage.');
      return;
    }

    setUploading(true);
    setMessage('');
    try {
      const body = new FormData();
      body.append('video', file);
      for (const [key, value] of Object.entries(form)) {
        body.append(key, value);
      }
      const uploadData = await fetchJson('/uploads', { method: 'POST', body });
      await refresh();
      setMessage(`Uploaded ${uploadData.upload.original_filename}.`);
    } catch (error) {
      setMessage(error.message);
    } finally {
      setUploading(false);
    }
  }

  async function processUpload(uploadId) {
    setProcessingId(uploadId);
    setMessage('');
    try {
      await fetchJson(`/uploads/${uploadId}/process`, { method: 'POST' });
      await refresh();
      setMessage('Processing complete. Review the map pins.');
    } catch (error) {
      setMessage(error.message);
      await refresh();
    } finally {
      setProcessingId(null);
    }
  }

  async function decide(anomalyId, decision) {
    const body = new FormData();
    body.append('decision', decision);
    body.append('notes', `Marked ${decision} in local review.`);
    await fetchJson(`/reviews/${anomalyId}/decision`, { method: 'POST', body });
    await refresh();
    setMessage(`Anomaly marked ${decision}.`);
  }

  async function createReport() {
    if (approvedIds.length === 0) {
      setMessage('Approve at least one anomaly before creating a report.');
      return;
    }
    const data = await fetchJson('/agency-reports', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        city: form.city || 'Pilot City',
        agency_name: 'City Engineering Office',
        anomaly_ids: approvedIds,
      }),
    });
    window.location.href = `${API_BASE}/agency-reports/${data.report.id}/export`;
  }

  const center = anomalies[0] ? [anomalies[0].lat, anomalies[0].lon] : [14.5995, 120.9842];

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">Local civic road evidence</p>
          <h1>PH Roadwatch</h1>
        </div>
        <button className="icon-button" onClick={refresh} title="Refresh data">
          <RefreshCw size={18} />
        </button>
      </header>

      <main className="workspace">
        <section className="left-rail">
          <form className="panel upload-panel" onSubmit={submitUpload}>
            <div className="panel-title">
              <FileVideo size={18} />
              <h2>Upload footage</h2>
            </div>
            <label>
              Video
              <input type="file" accept="video/*" onChange={(event) => setFile(event.target.files?.[0] || null)} />
            </label>
            <div className="field-grid">
              <label>
                City
                <input value={form.city} onChange={(event) => setForm({ ...form, city: event.target.value })} />
              </label>
              <label>
                Road
                <input value={form.road_name} onChange={(event) => setForm({ ...form, road_name: event.target.value })} />
              </label>
            </div>
            <label>
              Source URL
              <input value={form.source_url} onChange={(event) => setForm({ ...form, source_url: event.target.value })} />
            </label>
            <div className="field-grid">
              <label>
                Start lat
                <input value={form.route_start_lat} onChange={(event) => setForm({ ...form, route_start_lat: event.target.value })} />
              </label>
              <label>
                Start lon
                <input value={form.route_start_lon} onChange={(event) => setForm({ ...form, route_start_lon: event.target.value })} />
              </label>
              <label>
                End lat
                <input value={form.route_end_lat} onChange={(event) => setForm({ ...form, route_end_lat: event.target.value })} />
              </label>
              <label>
                End lon
                <input value={form.route_end_lon} onChange={(event) => setForm({ ...form, route_end_lon: event.target.value })} />
              </label>
            </div>
            <label className="checkbox-line">
              <input
                type="checkbox"
                checked={form.consent_accepted}
                onChange={(event) => setForm({ ...form, consent_accepted: event.target.checked })}
              />
              I own or have permission to process this footage.
            </label>
            <button className="primary-button" disabled={uploading}>
              {uploading ? 'Uploading...' : 'Upload video'}
            </button>
          </form>

          <section className="panel queue-panel">
            <div className="panel-title">
              <Play size={18} />
              <h2>Processing queue</h2>
            </div>
            <div className="queue-list">
              {uploads.length === 0 && <p className="muted">No uploads yet.</p>}
              {uploads.map((upload) => (
                <div className="queue-item" key={upload.id}>
                  <div>
                    <strong>{upload.original_filename}</strong>
                    <span>{upload.city} · {upload.detected_issue_count} issues</span>
                  </div>
                  <StatusPill tone={upload.status === 'processed' ? 'good' : upload.status === 'failed' ? 'bad' : 'neutral'}>
                    {upload.status}
                  </StatusPill>
                  <button
                    className="small-button"
                    onClick={() => processUpload(upload.id)}
                    disabled={processingId === upload.id || upload.status === 'processing'}
                  >
                    {processingId === upload.id ? 'Processing' : 'Process'}
                  </button>
                </div>
              ))}
            </div>
          </section>
        </section>

        <section className="map-stage">
          <div className="map-toolbar">
            <div>
              <MapPinned size={18} />
              <span>{anomalies.length} mapped anomalies</span>
            </div>
            <button className="secondary-button" onClick={createReport}>
              <Download size={16} />
              Export approved
            </button>
          </div>
          <MapContainer center={center} zoom={13} className="map">
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <FitToAnomalies anomalies={anomalies} />
            {anomalies.map((anomaly) => (
              <Marker
                key={anomaly.id}
                position={[anomaly.lat, anomaly.lon]}
                icon={markerIcon(anomaly.severity)}
                eventHandlers={{ click: () => setSelected(anomaly) }}
              >
                <Popup>
                  <strong>{anomaly.damage_class.replaceAll('_', ' ')}</strong>
                  <br />
                  {anomaly.severity} · {Math.round(anomaly.confidence * 100)}%
                </Popup>
              </Marker>
            ))}
          </MapContainer>
        </section>

        <aside className="right-rail">
          <section className="panel">
            <div className="panel-title">
              <ShieldCheck size={18} />
              <h2>Review</h2>
            </div>
            {!selected && <p className="muted">Select a map pin to inspect evidence and make a review decision.</p>}
            {selected && (
              <div className="review-detail">
                <h3>{selected.damage_class.replaceAll('_', ' ')}</h3>
                <div className="metric-grid">
                  <div>
                    <span>Severity</span>
                    <strong>{selected.severity}</strong>
                  </div>
                  <div>
                    <span>Confidence</span>
                    <strong>{Math.round(selected.confidence * 100)}%</strong>
                  </div>
                  <div>
                    <span>Observations</span>
                    <strong>{selected.observation_count}</strong>
                  </div>
                  <div>
                    <span>Status</span>
                    <strong>{selected.review_status}</strong>
                  </div>
                </div>
                <p className="muted">{selected.road_name || 'Unspecified road'} · {selected.location_confidence}</p>
                <div className="button-row">
                  <button className="approve-button" onClick={() => decide(selected.id, 'approved')}>
                    <CheckCircle2 size={16} />
                    Approve
                  </button>
                  <button className="warn-button" onClick={() => decide(selected.id, 'needs_more_data')}>
                    <CircleAlert size={16} />
                    More data
                  </button>
                  <button className="reject-button" onClick={() => decide(selected.id, 'rejected')}>
                    <XCircle size={16} />
                    Reject
                  </button>
                </div>
                <div className="evidence-list">
                  <h4>Evidence</h4>
                  {selectedDetail?.observations?.slice(0, 4).map((observation) => (
                    <div className="evidence-row" key={observation.id}>
                      <span>Frame {observation.frame_index}</span>
                      <span>{observation.damage_class.replaceAll('_', ' ')}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>

          <section className="panel legend-panel">
            <h2>Map legend</h2>
            {Object.entries(severityColors).map(([severity, color]) => (
              <div className="legend-row" key={severity}>
                <span style={{ backgroundColor: color }} />
                {severity}
              </div>
            ))}
          </section>
        </aside>
      </main>

      {message && <div className="toast">{message}</div>}
    </div>
  );
}

export default App;

