import { useEffect, useMemo, useState } from 'react';
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet';
import L from 'leaflet';
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CircleAlert,
  ClipboardList,
  Clock3,
  Download,
  Eye,
  FileCheck2,
  FileVideo,
  ListChecks,
  LocateFixed,
  MapPinned,
  Image as ImageIcon,
  Play,
  RefreshCw,
  Route,
  ShieldCheck,
  ShieldAlert,
  SlidersHorizontal,
  XCircle,
} from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000';

const severityColors = {
  minor: '#3f8f5b',
  moderate: '#d6a11d',
  severe: '#d95f30',
  critical: '#b91c1c',
};

function formatFileSize(bytes) {
  if (!bytes) return '';
  const megabytes = bytes / (1024 * 1024);
  if (megabytes >= 1) return `${megabytes.toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function formatDate(value) {
  if (!value) return 'Not yet';
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(value));
}

function formatLabel(value) {
  return value ? value.replaceAll('_', ' ') : 'Unknown';
}

function sortedCounts(counts = {}) {
  return Object.entries(counts).sort((first, second) => second[1] - first[1]);
}

function uniqueSorted(values) {
  return [...new Set(values.filter(Boolean))].sort((first, second) => first.localeCompare(second));
}

function formatModelName(value) {
  if (!value) return 'Unknown detector';
  if (value === 'demo_detector_v1') return 'Demo detector';
  if (value === 'yolo_optional_v1') return 'YOLO detector';
  return value.replaceAll('_', ' ');
}

function markerIcon(severity, state = 'normal') {
  const color = severityColors[severity] || '#334155';
  return L.divIcon({
    className: `road-marker road-marker--${state}`,
    html: `<span style="background:${color}"></span>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

function FitMapView({ anomalies, contribution, selectedUploadId }) {
  const map = useMap();

  useEffect(() => {
    const contributionPoints = contribution?.path?.map((item) => [item.lat, item.lon]) || [];
    const contributionAnomalyPoints = contribution?.anomalies?.map((item) => [item.lat, item.lon]) || [];

    if (selectedUploadId) {
      const selectedPoints = contributionPoints.length > 0 ? contributionPoints : contributionAnomalyPoints;
      if (selectedPoints.length === 0) return;
      map.fitBounds(L.latLngBounds(selectedPoints).pad(0.32), { maxZoom: 16 });
      return;
    }

    if (anomalies.length === 0) return;
    const bounds = L.latLngBounds(anomalies.map((item) => [item.lat, item.lon]));
    map.fitBounds(bounds.pad(0.25), { maxZoom: 15 });
  }, [anomalies, contribution, map, selectedUploadId]);

  return null;
}

function FocusSelectedAnomaly({ anomaly, focusRequest }) {
  const map = useMap();

  useEffect(() => {
    if (!anomaly || focusRequest === 0) return;
    map.flyTo([anomaly.lat, anomaly.lon], 18, { duration: 0.8 });
  }, [anomaly, focusRequest, map]);

  return null;
}

function StatusPill({ children, tone = 'neutral' }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

function CountChips({ counts, emptyLabel = 'None yet' }) {
  const entries = sortedCounts(counts);
  if (entries.length === 0) return <p className="muted compact">{emptyLabel}</p>;

  return (
    <div className="count-chip-list">
      {entries.map(([label, count]) => (
        <span className="count-chip" key={label}>
          {formatLabel(label)}
          <strong>{count}</strong>
        </span>
      ))}
    </div>
  );
}

function evidenceSrc(observation) {
  if (!observation?.evidence_url) return '';
  return `${API_BASE}${observation.evidence_url}`;
}

function App() {
  const [uploads, setUploads] = useState([]);
  const [anomalies, setAnomalies] = useState([]);
  const [selected, setSelected] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [selectedObservation, setSelectedObservation] = useState(null);
  const [mapFocusRequest, setMapFocusRequest] = useState(0);
  const [uploadExpanded, setUploadExpanded] = useState(true);
  const [uploadAutoCollapsed, setUploadAutoCollapsed] = useState(false);
  const [selectedUploadId, setSelectedUploadId] = useState(null);
  const [contribution, setContribution] = useState(null);
  const [contributionLoading, setContributionLoading] = useState(false);
  const [contributionError, setContributionError] = useState('');
  const [uploading, setUploading] = useState(false);
  const [processingId, setProcessingId] = useState(null);
  const [message, setMessage] = useState('');
  const [filters, setFilters] = useState({
    status: 'all',
    severity: 'all',
    damageClass: 'all',
    road: '',
  });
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

  const filteredAnomalies = useMemo(
    () => anomalies.filter((item) => {
      if (filters.status !== 'all' && item.review_status !== filters.status) return false;
      if (filters.severity !== 'all' && item.severity !== filters.severity) return false;
      if (filters.damageClass !== 'all' && item.damage_class !== filters.damageClass) return false;
      if (filters.road.trim()) {
        const haystack = `${item.road_name || ''} ${item.city || ''}`.toLowerCase();
        if (!haystack.includes(filters.road.trim().toLowerCase())) return false;
      }
      return true;
    }),
    [anomalies, filters],
  );

  const filterOptions = useMemo(
    () => ({
      statuses: uniqueSorted(anomalies.map((item) => item.review_status)),
      severities: uniqueSorted(anomalies.map((item) => item.severity)),
      damageClasses: uniqueSorted(anomalies.map((item) => item.damage_class)),
    }),
    [anomalies],
  );

  const approvedIds = useMemo(
    () => anomalies.filter((item) => item.review_status === 'approved').map((item) => item.id),
    [anomalies],
  );

  const reportableAnomalies = useMemo(
    () => anomalies.filter((item) => item.review_status === 'approved' && item.privacy_status === 'cleared'),
    [anomalies],
  );

  const approvedBlockedAnomalies = useMemo(
    () => anomalies.filter((item) => item.review_status === 'approved' && item.privacy_status !== 'cleared'),
    [anomalies],
  );

  const selectedUpload = useMemo(
    () => uploads.find((upload) => upload.id === selectedUploadId) || contribution?.upload || null,
    [contribution, selectedUploadId, uploads],
  );

  const contributionAnomalyIds = useMemo(
    () => new Set(contribution?.anomalies?.map((item) => item.id) || []),
    [contribution],
  );

  const contributionPath = useMemo(
    () => contribution?.path?.map((item) => [item.lat, item.lon]) || [],
    [contribution],
  );

  const contributionPreview = useMemo(() => {
    if (!selectedObservation) return null;
    return contribution?.anomalies
      ?.flatMap((anomaly) => anomaly.observations)
      .find((observation) => observation.id === selectedObservation.id) || null;
  }, [contribution, selectedObservation]);

  const reviewPreview = useMemo(() => {
    if (!selected) return null;
    if (selectedObservation?.anomaly_id === selected.id) return selectedObservation;
    return selectedDetail?.observations?.[0] || null;
  }, [selected, selectedDetail, selectedObservation]);

  async function fetchJson(path, options) {
    const response = await fetch(`${API_BASE}${path}`, options);
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || body.error || `Request failed: ${response.status}`);
    }
    return response.json();
  }

  async function loadContribution(uploadId) {
    if (!uploadId) {
      setContribution(null);
      setContributionError('');
      return null;
    }

    setContributionLoading(true);
    setContributionError('');
    try {
      const data = await fetchJson(`/uploads/${uploadId}/contribution`);
      setContribution(data);
      return data;
    } catch (error) {
      setContribution(null);
      setContributionError(error.message);
      return null;
    } finally {
      setContributionLoading(false);
    }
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
    if (uploads.length === 0) {
      setUploadExpanded(true);
      setUploadAutoCollapsed(false);
      return;
    }
    if (!uploadAutoCollapsed) {
      setUploadExpanded(false);
      setUploadAutoCollapsed(true);
    }
  }, [uploadAutoCollapsed, uploads.length]);

  useEffect(() => {
    loadContribution(selectedUploadId);
  }, [selectedUploadId]);

  useEffect(() => {
    if (!selected) {
      setSelectedDetail(null);
      return;
    }
    fetchJson(`/anomalies/${selected.id}`)
      .then(setSelectedDetail)
      .catch((error) => setMessage(error.message));
  }, [selected?.id]);

  function selectUpload(upload) {
    setSelectedUploadId(upload.id);
    setSelectedObservation(null);
  }

  function selectContributionAnomaly(anomaly, observation = anomaly.observations?.[0] || null) {
    const fresh = anomalies.find((item) => item.id === anomaly.id);
    setSelected(fresh || anomaly);
    setSelectedObservation(observation);
  }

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
      setSelectedUploadId(uploadData.upload.id);
      setMessage(`Uploaded ${uploadData.upload.original_filename}. Ready to process.`);
    } catch (error) {
      setMessage(error.message);
    } finally {
      setUploading(false);
    }
  }

  async function processUpload(uploadId) {
    setProcessingId(uploadId);
    setSelectedUploadId(uploadId);
    setMessage('');
    try {
      await fetchJson(`/uploads/${uploadId}/process`, { method: 'POST' });
      await refresh();
      await loadContribution(uploadId);
      setMessage('Processing complete. Your contribution is highlighted on the map.');
    } catch (error) {
      setMessage(error.message);
      await refresh();
      await loadContribution(uploadId);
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
    if (selectedUploadId) await loadContribution(selectedUploadId);
    setMessage(`Anomaly marked ${decision}.`);
  }

  async function setPrivacy(anomalyId, status) {
    const body = new FormData();
    body.append('status', status);
    body.append('notes', status === 'cleared' ? 'Manual privacy check cleared in local review.' : 'Manual privacy check requires redaction before export.');
    await fetchJson(`/privacy/${anomalyId}/clearance`, { method: 'POST', body });
    await refresh();
    if (selectedUploadId) await loadContribution(selectedUploadId);
    setMessage(status === 'cleared' ? 'Evidence cleared for local report export.' : 'Marked for redaction before export.');
  }

  async function createReport() {
    if (reportableAnomalies.length === 0) {
      setMessage('Approve and privacy-clear at least one anomaly before creating a report.');
      return;
    }
    const data = await fetchJson('/agency-reports', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        city: form.city || 'Pilot City',
        agency_name: 'City Engineering Office',
        anomaly_ids: reportableAnomalies.map((item) => item.id),
      }),
    });
    window.location.href = `${API_BASE}/agency-reports/${data.report.id}/export`;
  }

  function zoomToSelectedSpot() {
    if (!selected) return;
    setMapFocusRequest((request) => request + 1);
    setMessage(`Zooming to ${formatLabel(selected.damage_class)} on the map.`);
  }

  const center = filteredAnomalies[0] ? [filteredAnomalies[0].lat, filteredAnomalies[0].lon] : [14.5995, 120.9842];
  const uploadSummary = file
    ? { label: file.name, meta: formatFileSize(file.size) }
    : selectedUpload
      ? { label: selectedUpload.original_filename, meta: selectedUpload.status }
      : uploads[0]
        ? { label: uploads[0].original_filename, meta: uploads[0].status }
        : { label: 'No video selected', meta: 'Ready for footage' };
  const mapSubtitle = selectedUpload
    ? `${contribution?.summary?.unique_mapped_anomalies || 0} contributed map dots`
    : `${filteredAnomalies.length} of ${anomalies.length} mapped anomalies`;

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
          <form className={`panel upload-panel ${uploadExpanded ? 'expanded' : 'collapsed'}`} onSubmit={submitUpload}>
            <div className="panel-title">
              <div className="panel-heading">
                <FileVideo size={18} />
                <h2>Upload footage</h2>
              </div>
              <button
                aria-expanded={uploadExpanded}
                className="panel-toggle"
                onClick={() => setUploadExpanded((expanded) => !expanded)}
                title={uploadExpanded ? 'Collapse upload form' : 'Expand upload form'}
                type="button"
              >
                {uploadExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </button>
            </div>
            <div className={`upload-compact ${file ? 'ready' : ''}`} aria-live="polite">
              {file ? <FileCheck2 size={16} /> : <FileVideo size={16} />}
              <span>{uploadSummary.label}</span>
              <strong>{uploadSummary.meta}</strong>
            </div>
            <div className="upload-form-fields" hidden={!uploadExpanded}>
              <label>
                Video
                <input type="file" accept="video/*" onChange={(event) => setFile(event.target.files?.[0] || null)} />
              </label>
              <div className={`selected-file ${file ? 'ready' : ''}`} aria-live="polite">
                {file ? (
                  <>
                    <FileCheck2 size={16} />
                    <span>{file.name}</span>
                    <strong>{formatFileSize(file.size)}</strong>
                  </>
                ) : (
                  <>
                    <FileVideo size={16} />
                    <span>No video selected</span>
                  </>
                )}
              </div>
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
            </div>
          </form>

          <section className="panel queue-panel">
            <div className="panel-title">
              <Play size={18} />
              <h2>Processing queue</h2>
            </div>
            <div className="queue-list">
              {uploads.length === 0 && <p className="muted">No uploads yet.</p>}
              {uploads.map((upload) => {
                const selectedQueueItem = upload.id === selectedUploadId;
                const canProcess = upload.status === 'uploaded' || upload.status === 'failed';
                return (
                  <div
                    className={`queue-item ${selectedQueueItem ? 'selected' : ''}`}
                    key={upload.id}
                    onClick={() => selectUpload(upload)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault();
                        selectUpload(upload);
                      }
                    }}
                    role="button"
                    tabIndex={0}
                  >
                    <div className="queue-main">
                      <strong>{upload.original_filename}</strong>
                      <span>{upload.road_name || upload.city} · {upload.detected_issue_count} issues</span>
                    </div>
                    <StatusPill tone={upload.status === 'processed' ? 'good' : upload.status === 'failed' ? 'bad' : 'neutral'}>
                      {upload.status}
                    </StatusPill>
                    <button
                      className="small-button queue-action"
                      onClick={(event) => {
                        event.stopPropagation();
                        if (canProcess && processingId !== upload.id && upload.status !== 'processing') processUpload(upload.id);
                        else selectUpload(upload);
                      }}
                      disabled={processingId === upload.id || upload.status === 'processing'}
                      type="button"
                    >
                      {processingId === upload.id ? 'Processing' : canProcess ? 'Process' : 'View map'}
                    </button>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="panel contribution-panel">
            <div className="panel-title">
              <Route size={18} />
              <h2>Your contribution</h2>
            </div>
            {!selectedUpload && <p className="muted">Select an upload to see how it changed the map.</p>}
            {selectedUpload && (
              <div className="contribution-detail">
                <div className="video-summary">
                  <div>
                    <span>Selected video</span>
                    <strong>{selectedUpload.original_filename}</strong>
                    <p>{selectedUpload.road_name || selectedUpload.city}</p>
                  </div>
                  <StatusPill tone={selectedUpload.status === 'processed' ? 'good' : selectedUpload.status === 'failed' ? 'bad' : 'neutral'}>
                    {selectedUpload.status}
                  </StatusPill>
                </div>

                <div className="metadata-list">
                  <span><Clock3 size={14} /> Uploaded {formatDate(selectedUpload.created_at)}</span>
                  <span><ListChecks size={14} /> Processed {formatDate(selectedUpload.processed_at)}</span>
                </div>

                {selectedUpload.processing_error && <p className="error-note">{selectedUpload.processing_error}</p>}
                {contributionLoading && <p className="muted">Loading contribution details...</p>}
                {contributionError && <p className="error-note">{contributionError}</p>}

                {contribution && (
                  <>
                    <div className="metric-grid contribution-metrics">
                      <div>
                        <span>Detected</span>
                        <strong>{contribution.summary.total_detections}</strong>
                      </div>
                      <div>
                        <span>Map dots</span>
                        <strong>{contribution.summary.unique_mapped_anomalies}</strong>
                      </div>
                      <div>
                        <span>Approved</span>
                        <strong>{contribution.summary.approved_count}</strong>
                      </div>
                      <div>
                        <span>Report ready</span>
                        <strong>{contribution.summary.report_ready_count}</strong>
                      </div>
                    </div>

                    <div className="summary-block">
                      <h4>Detected in video</h4>
                      <CountChips counts={contribution.summary.damage_class_counts} />
                    </div>
                    <div className="summary-block">
                      <h4>Severity breakdown</h4>
                      <CountChips counts={contribution.summary.severity_counts} />
                    </div>
                    <div className="summary-block">
                      <h4>Detector source</h4>
                      <CountChips counts={contribution.summary.model_counts} />
                      {!contribution.summary.model_backed && (
                        <p className="muted compact">Workflow test output from deterministic demo detections.</p>
                      )}
                    </div>
                    <div className="summary-block">
                      <h4>Output status</h4>
                      <CountChips counts={contribution.summary.review_status_counts} />
                    </div>
                    <div className="summary-block">
                      <h4>Privacy status</h4>
                      <CountChips counts={contribution.summary.privacy_status_counts} />
                    </div>

                    <div className="contribution-list">
                      <div className="contribution-list-header">
                        <h4>Connected map dots</h4>
                        <span>{contribution.anomalies.length}</span>
                      </div>
                      {contribution.anomalies.length === 0 && <p className="muted compact">No mapped issues yet. Process this upload to generate contribution dots.</p>}
                      <div className="contribution-scroll">
                        {contribution.anomalies.map((anomaly) => (
                          <button
                            className={`contribution-item ${selectedObservation?.id === anomaly.observations[0]?.id ? 'selected' : ''}`}
                            key={anomaly.id}
                            onClick={() => selectContributionAnomaly(anomaly)}
                            type="button"
                          >
                            <span className="severity-dot" style={{ backgroundColor: severityColors[anomaly.severity] || '#334155' }} />
                            <span>
                              <strong>{formatLabel(anomaly.damage_class)}</strong>
                              <small>{anomaly.observations.length} frame hit{anomaly.observations.length === 1 ? '' : 's'} · {anomaly.review_status} · {anomaly.privacy_status}</small>
                            </span>
                            <Eye size={15} />
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="frame-preview">
                      <h4>Detected frame</h4>
                      {contributionPreview ? (
                        <>
                          <img
                            alt={`${formatLabel(contributionPreview.damage_class)} detected on frame ${contributionPreview.frame_index}`}
                            src={evidenceSrc(contributionPreview)}
                          />
                          <div className="frame-caption">
                            <span>Frame {contributionPreview.frame_index}</span>
                            <strong>{formatLabel(contributionPreview.damage_class)} · {Math.round(contributionPreview.confidence * 100)}%</strong>
                            <em>{formatModelName(contributionPreview.model_name)}</em>
                          </div>
                        </>
                      ) : (
                        <div className="empty-frame-preview">
                          <ImageIcon size={18} />
                          <span>Click a connected map dot to see the detected frame.</span>
                        </div>
                      )}
                    </div>
                  </>
                )}
              </div>
            )}
          </section>
        </section>

        <section className="map-stage">
          <div className="map-toolbar">
            <div>
              <MapPinned size={18} />
              <span>{mapSubtitle}</span>
            </div>
            <button className="secondary-button" onClick={createReport}>
              <Download size={16} />
              Export reportable
            </button>
          </div>
          <div className="filter-bar">
            <span className="filter-heading"><SlidersHorizontal size={15} /> Filters</span>
            <label>
              Status
              <select value={filters.status} onChange={(event) => setFilters({ ...filters, status: event.target.value })}>
                <option value="all">All</option>
                {filterOptions.statuses.map((status) => <option key={status} value={status}>{formatLabel(status)}</option>)}
              </select>
            </label>
            <label>
              Severity
              <select value={filters.severity} onChange={(event) => setFilters({ ...filters, severity: event.target.value })}>
                <option value="all">All</option>
                {filterOptions.severities.map((severity) => <option key={severity} value={severity}>{formatLabel(severity)}</option>)}
              </select>
            </label>
            <label>
              Class
              <select value={filters.damageClass} onChange={(event) => setFilters({ ...filters, damageClass: event.target.value })}>
                <option value="all">All</option>
                {filterOptions.damageClasses.map((damageClass) => <option key={damageClass} value={damageClass}>{formatLabel(damageClass)}</option>)}
              </select>
            </label>
            <label>
              Road
              <input value={filters.road} onChange={(event) => setFilters({ ...filters, road: event.target.value })} />
            </label>
          </div>
          <MapContainer center={center} zoom={13} className="map">
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <FitMapView anomalies={filteredAnomalies} contribution={contribution} selectedUploadId={selectedUploadId} />
            <FocusSelectedAnomaly anomaly={selected} focusRequest={mapFocusRequest} />
            {contributionPath.length > 1 && (
              <Polyline interactive={false} positions={contributionPath} pathOptions={{ color: '#2d6f8f', weight: 4, opacity: 0.72 }} />
            )}
            {contribution?.path?.map((point, index) => (
              <CircleMarker
                center={[point.lat, point.lon]}
                interactive={false}
                key={`${point.frame_index}-${index}`}
                pathOptions={{ color: '#ffffff', fillColor: '#2d6f8f', fillOpacity: 0.85, weight: 2 }}
                radius={5}
              />
            ))}
            {filteredAnomalies.map((anomaly) => {
              const contributed = contributionAnomalyIds.has(anomaly.id);
              const state = selected?.id === anomaly.id
                ? 'selected'
                : selectedUploadId && !contributed
                  ? 'faded'
                  : contributed
                    ? 'contributed'
                    : 'normal';
              return (
                <Marker
                  key={anomaly.id}
                  position={[anomaly.lat, anomaly.lon]}
                  icon={markerIcon(anomaly.severity, state)}
                  eventHandlers={{ click: () => setSelected(anomaly) }}
                >
                  <Popup>
                    <strong>{formatLabel(anomaly.damage_class)}</strong>
                    <br />
                    {anomaly.severity} · {Math.round(anomaly.confidence * 100)}%
                  </Popup>
                </Marker>
              );
            })}
          </MapContainer>
        </section>

        <aside className="right-rail">
          <section className="panel">
            <div className="panel-title">
              <ShieldCheck size={18} />
              <h2>Review</h2>
            </div>
            {!selected && <p className="muted">Select a map pin or a connected dot to inspect evidence and make a review decision.</p>}
            {selected && (
              <div className="review-detail">
                <h3>{formatLabel(selected.damage_class)}</h3>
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
                  <div>
                    <span>Privacy</span>
                    <strong>{selected.privacy_status}</strong>
                  </div>
                </div>
                <p className="muted">{selected.road_name || 'Unspecified road'} · {selected.location_confidence}</p>
                <button className="map-focus-button" onClick={zoomToSelectedSpot} type="button">
                  <LocateFixed size={16} />
                  Zoom to map spot
                </button>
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
                <div className="privacy-actions">
                  <div>
                    <ShieldAlert size={16} />
                    <span>Manual privacy check</span>
                  </div>
                  <div className="button-row">
                    <button className="clear-button" onClick={() => setPrivacy(selected.id, 'cleared')} type="button">
                      <ShieldCheck size={16} />
                      Clear
                    </button>
                    <button className="warn-button" onClick={() => setPrivacy(selected.id, 'redaction_needed')} type="button">
                      <CircleAlert size={16} />
                      Redact
                    </button>
                  </div>
                </div>
                <div className="evidence-list">
                  <h4>Evidence</h4>
                  {reviewPreview && (
                    <div className="review-frame-preview">
                      <img
                        alt={`${formatLabel(reviewPreview.damage_class)} evidence on frame ${reviewPreview.frame_index}`}
                        src={evidenceSrc(reviewPreview)}
                      />
                      <div className="frame-caption">
                        <span>Selected frame {reviewPreview.frame_index}</span>
                        <strong>{formatLabel(reviewPreview.damage_class)} · {Math.round(reviewPreview.confidence * 100)}%</strong>
                        <em>{formatModelName(reviewPreview.model_name)}</em>
                      </div>
                    </div>
                  )}
                  {selectedDetail?.observations?.slice(0, 4).map((observation) => (
                    <button
                      className={`evidence-row ${reviewPreview?.id === observation.id ? 'selected' : ''}`}
                      key={observation.id}
                      onClick={() => setSelectedObservation(observation)}
                      type="button"
                    >
                      <span>Frame {observation.frame_index}</span>
                      <span>{formatLabel(observation.damage_class)}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </section>

          <section className="panel report-builder-panel">
            <div className="panel-title">
              <ClipboardList size={18} />
              <h2>Report builder</h2>
            </div>
            <div className="report-builder-summary">
              <div>
                <span>Approved</span>
                <strong>{approvedIds.length}</strong>
              </div>
              <div>
                <span>Reportable</span>
                <strong>{reportableAnomalies.length}</strong>
              </div>
            </div>
            {reportableAnomalies.length === 0 && <p className="muted compact">Approve evidence and clear privacy before exporting an agency bundle.</p>}
            {reportableAnomalies.map((anomaly) => (
              <button className="report-row ready" key={anomaly.id} onClick={() => setSelected(anomaly)} type="button">
                <span>{formatLabel(anomaly.damage_class)}</span>
                <strong>{anomaly.severity}</strong>
              </button>
            ))}
            {approvedBlockedAnomalies.length > 0 && (
              <div className="blocked-report-list">
                <h4>Needs privacy review</h4>
                {approvedBlockedAnomalies.map((anomaly) => (
                  <button className="report-row blocked" key={anomaly.id} onClick={() => setSelected(anomaly)} type="button">
                    <span>{formatLabel(anomaly.damage_class)}</span>
                    <strong>{formatLabel(anomaly.privacy_status)}</strong>
                  </button>
                ))}
              </div>
            )}
            <button className="secondary-button full-width" disabled={reportableAnomalies.length === 0} onClick={createReport} type="button">
              <Download size={16} />
              Export {reportableAnomalies.length} item{reportableAnomalies.length === 1 ? '' : 's'}
            </button>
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
