import { useState } from "react";
import { motion } from "framer-motion";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  Cpu,
  Download,
  Eye,
  FileText,
  Heart,
  HelpCircle,
  Moon,
  Palette,
  Printer,
  RotateCcw,
  ShieldAlert,
  Sun,
  Trash2,
} from "lucide-react";
import avatar3d from "../assets/3d/avatar-3d.jpg";
import languages from "../languages";
import {
  getApiBaseUrl,
  VISION_PROVIDERS,
} from "../services/api";
import { COLOR_PALETTES, DEFAULT_PALETTE } from "../themes";
import {
  DocumentChatPanel,
  ProviderErrorCard,
  StructuredFindingsView,
} from "./AnalysisFindings";
import VoiceAssistant from "./VoiceAssistant";
import {
  ClayBulb3D,
  ClayChart3D,
  ClayDoc3D,
  ClayShield3D,
  ClayTarget3D,
} from "./Clay3DIcons";
import Tilt3DCard from "./Tilt3DCard";

const GUIDE_TEMPLATES = [
  {
    id: "cbc",
    title: "Complete Blood Count (CBC)",
    category: "Lab Reports",
    desc: "Learn how hemoglobin, WBC, RBC, and platelet sections are structured.",
  },
  {
    id: "lipid",
    title: "Lipid & Cholesterol Panel",
    category: "Lab Reports",
    desc: "Clear breakdown of HDL, LDL, triglycerides, and reference units.",
  },
  {
    id: "rx-standard",
    title: "Doctor Prescription Sheet",
    category: "Prescriptions",
    desc: "Understand medication schedules, timing symbols (OD/BD), and notes.",
  },
  {
    id: "thyroid",
    title: "Thyroid Function (TSH / T3 / T4)",
    category: "Lab Reports",
    desc: "Visual guide to hormone range indicators and lab formatting.",
  },
  {
    id: "discharge",
    title: "Clinical Discharge Summary",
    category: "Clinical",
    desc: "Navigate follow-up care notes, vitals tables, and instructions.",
  },
  {
    id: "imaging",
    title: "Radiology & Scan Report",
    category: "Imaging",
    desc: "Understand Impression vs Findings sections in diagnostic reports.",
  },
];

/**
 * Dedicated Split-Screen Detailed Report View
 */
export function DetailedReportView({
  file,
  imagePreviewUrl,
  documentType,
  selectedLanguage,
  analysisStarted,
  analysisResult = null,
  analysisError = null,
  translatedResult = null,
  isTranslating = false,
  translateError = "",
  visionProvider = "gemini",
  onTranslateLanguage,
  onRetryAnalyze,
  onGoToAnalyze,
}) {
  const [activeBoxKey, setActiveBoxKey] = useState(null);
  const [selectedItemRequest, setSelectedItemRequest] = useState(null);
  const [showRegions, setShowRegions] = useState(true);
  const [targetLangCode, setTargetLangCode] = useState(null);
  const effectiveTargetLang = targetLangCode || selectedLanguage?.code || "en";

  const overlayBoxes = [];
  if (analysisResult) {
    (analysisResult.tests || []).forEach((t, idx) => {
      if (Array.isArray(t.bbox) && t.bbox.length === 4) {
        overlayBoxes.push({ key: `test-${idx}`, label: t.name, bbox: t.bbox });
      }
    });
    (analysisResult.medicines || []).forEach((m, idx) => {
      if (Array.isArray(m.bbox) && m.bbox.length === 4) {
        overlayBoxes.push({
          key: `med-${idx}`,
          label: m.name || "Medicine",
          bbox: m.bbox,
        });
      }
    });
    (analysisResult.diagrams || []).forEach((d, idx) => {
      if (Array.isArray(d.bbox) && d.bbox.length === 4) {
        overlayBoxes.push({
          key: `diag-${idx}`,
          label: d.title || d.diagram_type,
          bbox: d.bbox,
        });
      }
    });
  }

  const sectionsChecked = [
    "Magic-Byte Signature & Size",
    "PyMuPDF / Pillow Page Intake",
    "Non-Destructive Quality Check",
    "Clinical Units & Range Guardrails",
    "Safety & Zero-Diagnosis Notice",
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div>
          <h2>Detailed Document Report</h2>
          <p>
            Split-screen preview of your uploaded medical document, highlighted
            source regions, validated findings, and grounded document Q&amp;A.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <motion.button
            type="button"
            className="btn-clay-secondary"
            onClick={() => window.print()}
            whileTap={{ scale: 0.96 }}
          >
            <Printer size={15} />
            <span>Print View</span>
          </motion.button>
          <motion.button
            type="button"
            className="btn-clay-primary"
            onClick={onGoToAnalyze}
            whileTap={{ scale: 0.96 }}
          >
            <span>Upload / Change File</span>
            <ArrowRight size={15} />
          </motion.button>
        </div>
      </div>

      {analysisResult && (
        <VoiceAssistant
          key={`${analysisResult.analysis_id}-${translatedResult?.target_language_code || translatedResult?.target_language || effectiveTargetLang}`}
          analysis={analysisResult}
          languageCode={
            translatedResult?.target_language_code ||
            translatedResult?.target_language ||
            effectiveTargetLang
          }
          visionProvider={visionProvider}
          activeBoxKey={activeBoxKey}
          selectedItemRequest={selectedItemRequest}
        />
      )}

      <div className="report-split-grid">
        {/* Left: Document Preview + Approximate Bounding Box Highlight Overlay */}
        <Tilt3DCard className="clay-card report-panel" intensity={2} lift={-2}>
          <div className="card-header-row">
            <div className="card-title-group">
              <ClayDoc3D size={28} />
              <h3>Original Document Preview</h3>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              {overlayBoxes.length > 0 && (
                <button
                  type="button"
                  className={`filter-pill-btn ${showRegions ? "is-active" : ""}`}
                  onClick={() => setShowRegions((prev) => !prev)}
                >
                  <Eye size={13} />
                  <span>Regions ({overlayBoxes.length})</span>
                </button>
              )}
              <span className="mint-pill">
                {analysisResult?.document_type || documentType}
              </span>
            </div>
          </div>

          {imagePreviewUrl ? (
            <div className="preview-bbox-stage">
              <img
                src={imagePreviewUrl}
                alt="Uploaded medical document"
                className="preview-img"
                style={{ maxHeight: 460 }}
              />
              {showRegions &&
                overlayBoxes.map((item) => {
                  const [ymin, xmin, ymax, xmax] = item.bbox;
                  return (
                    <div
                      key={item.key}
                      className={`preview-bbox-overlay ${
                        activeBoxKey === item.key ? "is-active" : ""
                      }`}
                      style={{
                        top: `${Math.max(0, Math.min(98, ymin / 10))}%`,
                        left: `${Math.max(0, Math.min(98, xmin / 10))}%`,
                        height: `${Math.max(3, Math.min(100, (ymax - ymin) / 10))}%`,
                        width: `${Math.max(3, Math.min(100, (xmax - xmin) / 10))}%`,
                      }}
                    >
                      {activeBoxKey === item.key && (
                        <span className="preview-bbox-label">{item.label}</span>
                      )}
                    </div>
                  );
                })}
            </div>
          ) : file ? (
            <div className="pdf-file-box">
              <div className="pdf-badge-3d">
                <FileText size={22} />
              </div>
              <div>
                <strong>{file.name}</strong>
                <p>
                  PDF Document • {(file.size / (1024 * 1024)).toFixed(2)} MB
                  {analysisResult?.page_count
                    ? ` • ${analysisResult.page_count} page(s)`
                    : ""}
                </p>
              </div>
            </div>
          ) : (
            <div
              className="clay-dropzone"
              onClick={onGoToAnalyze}
              style={{ minHeight: 240 }}
            >
              <ClayDoc3D size={46} />
              <h4 style={{ marginTop: 10 }}>No document uploaded yet</h4>
              <p>Click to go to the Upload Studio and attach a report or Rx.</p>
            </div>
          )}

          {analysisResult?.pages?.length > 0 && (
            <div className="tag-cloud" style={{ marginTop: 14 }}>
              {analysisResult.pages.map((pg) => (
                <span key={pg.page_number} className="mint-pill">
                  Page {pg.page_number}: {pg.width}×{pg.height}px (Clarity{" "}
                  {Math.round((pg.quality?.quality_score || 0) * 100)}%)
                </span>
              ))}
            </div>
          )}
        </Tilt3DCard>

        {/* Right: Structured Vision AI Extraction & Translation */}
        <Tilt3DCard className="clay-card report-panel" intensity={2} lift={-2}>
          <div className="card-header-row">
            <div className="card-title-group">
              <ClayChart3D size={28} />
              <h3>
                {analysisResult
                  ? "Validated Multimodal Analysis"
                  : "Pipeline & Readiness Insights"}
              </h3>
            </div>
            <span className="mint-pill">
              {analysisResult
                ? "Completed"
                : analysisStarted
                  ? "Prepared"
                  : "Preview"}
            </span>
          </div>

          {analysisResult ? (
            <StructuredFindingsView
              analysis={analysisResult}
              translatedResult={translatedResult}
              activeBoxKey={activeBoxKey}
              onSelectBox={setActiveBoxKey}
              onExplainItem={(payload) =>
                setSelectedItemRequest({ ...payload, nonce: Date.now() })
              }
              targetLanguageCode={effectiveTargetLang}
              availableLanguages={languages}
              onChangeTargetLanguage={(code) => setTargetLangCode(code)}
              onTranslateLanguage={(code) => onTranslateLanguage?.(code)}
              isTranslating={isTranslating}
              translateError={translateError}
              visionProvider={visionProvider}
            />
          ) : (
            <>
              {analysisError && (
                <ProviderErrorCard
                  error={analysisError}
                  onRetry={onRetryAnalyze}
                />
              )}

              <div
                className="result-tiles-grid"
                style={{ gridTemplateColumns: "repeat(2, 1fr)", marginTop: 12 }}
              >
                <div className="result-clay-tile">
                  <span>Document Type</span>
                  <strong>{documentType}</strong>
                </div>
                <div className="result-clay-tile">
                  <span>Output Language</span>
                  <strong>
                    {selectedLanguage?.name} ({selectedLanguage?.nativeName})
                  </strong>
                </div>
              </div>

              <div style={{ marginTop: 18 }}>
                <div className="field-label">
                  <span>Active FastAPI Safety &amp; Intake Checks</span>
                </div>
                <div className="tag-cloud">
                  {sectionsChecked.map((tag) => (
                    <span key={tag} className="skill-tag-emerald">
                      <CheckCircle2 size={13} />
                      <span>{tag}</span>
                    </span>
                  ))}
                </div>
              </div>

              <div className="next-step-box" style={{ marginTop: 18 }}>
                <strong>Ready:</strong> Upload a document in the Upload Studio and
                click <strong>Analyse Document</strong> to view extracted lab
                tests, medications, diagrams, and grounded chat answers here.
              </div>
            </>
          )}
        </Tilt3DCard>
      </div>

      {analysisResult && (
        <DocumentChatPanel
          analysis={analysisResult}
          languageCode={
            translatedResult?.target_language_code ||
            translatedResult?.target_language ||
            effectiveTargetLang
          }
          visionProvider={visionProvider}
        />
      )}
    </motion.div>
  );
}

/**
 * Document Guides & Format Templates View with Category Filters & 3D Tilt
 */
export function GuidesView({ onUseDocumentType }) {
  const [category, setCategory] = useState("All");
  const [favorites, setFavorites] = useState(["cbc", "rx-standard"]);

  const categories = ["All", "Lab Reports", "Prescriptions", "Clinical", "Imaging"];

  const filtered =
    category === "All"
      ? GUIDE_TEMPLATES
      : GUIDE_TEMPLATES.filter((t) => t.category === category);

  const toggleFav = (id) => {
    setFavorites((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div>
          <h2>Medical Document Guides</h2>
          <p>
            Explore common report formats and prescription layouts supported by
            AI Medical.
          </p>
        </div>

        <div className="filter-pills-row">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              className={`filter-pill-btn ${category === cat ? "is-active" : ""}`}
              onClick={() => setCategory(cat)}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      <div className="templates-grid-3">
        {filtered.map((item, idx) => {
          const isFav = favorites.includes(item.id);
          return (
            <Tilt3DCard
              key={item.id}
              className="clay-card template-card-full"
              intensity={7}
              lift={-6}
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, delay: idx * 0.06 }}
            >
              <div>
                <div className="card-header-row" style={{ marginBottom: 10 }}>
                  <span className="mint-pill">{item.category}</span>
                  <button
                    type="button"
                    className="clay-icon-btn"
                    style={{ width: 34, height: 34 }}
                    onClick={() => toggleFav(item.id)}
                    aria-label={`Favorite ${item.title}`}
                  >
                    <Heart
                      size={15}
                      fill={isFav ? "var(--terracotta)" : "none"}
                      color={isFav ? "var(--terracotta)" : "var(--text-muted)"}
                    />
                  </button>
                </div>

                <div className="mini-template-sheet" style={{ height: 74 }}>
                  <div className="sheet-bar" style={{ width: "65%", background: "var(--coral)" }} />
                  <div className="sheet-bar" style={{ width: "92%" }} />
                  <div className="sheet-bar" style={{ width: "78%" }} />
                  <div className="sheet-bar" style={{ width: "50%", background: "var(--mint)" }} />
                </div>

                <h4
                  style={{
                    fontFamily: "Plus Jakarta Sans, sans-serif",
                    fontSize: 16,
                    fontWeight: 700,
                    marginTop: 10,
                  }}
                >
                  {item.title}
                </h4>
                <p style={{ fontSize: 13, color: "var(--text-muted)", marginTop: 4 }}>
                  {item.desc}
                </p>
              </div>

              <button
                type="button"
                className="btn-clay-secondary"
                style={{ width: "100%", justifyContent: "center" }}
                onClick={() =>
                  onUseDocumentType(
                    item.category === "Prescriptions"
                      ? "Prescription"
                      : "Medical Report"
                  )
                }
              >
                <Download size={14} />
                <span>Analyse This Type</span>
              </button>
            </Tilt3DCard>
          );
        })}
      </div>
    </motion.div>
  );
}

/**
 * History & Document Library View
 */
export function LibraryView({
  history,
  onJumpToAnalyze,
  onOpenHistoryItem,
  onDeleteHistoryItem,
}) {
  const [viewMode, setViewMode] = useState("grid");

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div>
          <h2>My Document Library</h2>
          <p>
            Saved backend analyses and current session uploads appear here.
          </p>
        </div>

        <div className="filter-pills-row">
          <button
            type="button"
            className={`filter-pill-btn ${viewMode === "grid" ? "is-active" : ""}`}
            onClick={() => setViewMode("grid")}
          >
            Grid View
          </button>
          <button
            type="button"
            className={`filter-pill-btn ${viewMode === "list" ? "is-active" : ""}`}
            onClick={() => setViewMode("list")}
          >
            List View
          </button>
        </div>
      </div>

      {history.length === 0 ? (
        <div className="clay-card" style={{ padding: 40, textAlign: "center" }}>
          <div style={{ display: "inline-block", marginBottom: 12 }}>
            <ClayDoc3D size={56} />
          </div>
          <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif", fontSize: 19 }}>
            No documents analysed yet
          </h3>
          <p style={{ fontSize: 14, color: "var(--text-muted)", marginTop: 6 }}>
            Upload a medical report or prescription and click Analyse Document
            to view and revisit it here.
          </p>
          <button
            type="button"
            className="btn-clay-primary"
            style={{ marginTop: 18 }}
            onClick={onJumpToAnalyze}
          >
            <span>Upload Your First Document</span>
            <ArrowRight size={15} />
          </button>
        </div>
      ) : (
        <div
          className={viewMode === "grid" ? "templates-grid-3" : "mini-list"}
        >
          {history.map((entry) => (
            <Tilt3DCard
              key={entry.id}
              className="clay-card template-card-full"
              intensity={4}
              lift={-3}
            >
              <div className="card-header-row" style={{ marginBottom: 4 }}>
                <span className="mint-pill">{entry.documentType}</span>
                <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  {entry.time}
                </span>
              </div>
              <div>
                <h4 style={{ fontSize: 15, fontWeight: 700, wordBreak: "break-word" }}>
                  {entry.fileName}
                </h4>
                <p style={{ fontSize: 12.5, color: "var(--text-muted)", marginTop: 4 }}>
                  Language: {entry.languageLabel}
                </p>
                {entry.summary && (
                  <p style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
                    {entry.summary}
                  </p>
                )}
              </div>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  marginTop: 8,
                  flexWrap: "wrap",
                }}
              >
                <span className="skill-tag-emerald">
                  <CheckCircle2 size={13} />
                  <span>{entry.fromBackend ? "Analyzed" : "Session"}</span>
                </span>
                <div style={{ display: "flex", gap: 6 }}>
                  {entry.fromBackend && onOpenHistoryItem && (
                    <button
                      type="button"
                      className="btn-clay-secondary"
                      onClick={() => onOpenHistoryItem(entry.id)}
                    >
                      <Eye size={13} />
                      <span>Open</span>
                    </button>
                  )}
                  {onDeleteHistoryItem && (
                    <button
                      type="button"
                      className="btn-clay-secondary"
                      aria-label={`Delete ${entry.fileName}`}
                      onClick={() => onDeleteHistoryItem(entry.id, entry.fromBackend)}
                    >
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              </div>
            </Tilt3DCard>
          ))}
        </div>
      )}
    </motion.div>
  );
}

/**
 * Safety & Help Support View
 */
export function SafetyHelpView() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="safety-clay-card">
        <div className="safety-clay-head">
          <ShieldAlert size={22} />
          <h3>Important Medical Safety Notice</h3>
        </div>
        <p>
          This system is designed for informational assistance only. It does not
          diagnose diseases, prescribe new medicines, change medication dosage,
          or tell users to stop or start medication.
        </p>
        <p>
          If information is unclear or uncertain, it should be verified with a
          qualified healthcare professional.
        </p>
      </div>

      <div className="templates-grid-3">
        {[
          {
            icon: <ClayShield3D size={34} />,
            title: "Supported File Formats",
            text: "Upload clear JPG, PNG, WEBP images or PDF documents up to 10 MB.",
          },
          {
            icon: <ClayBulb3D size={34} />,
            title: "Multilingual Output",
            text: "Choose from 50+ Indian and international languages using search.",
          },
          {
            icon: <ClayTarget3D size={34} />,
            title: "Academic Vision AI Project",
            text: "Built to connect cleanly with a Python FastAPI Vision AI service.",
          },
        ].map((card) => (
          <Tilt3DCard
            key={card.title}
            className="clay-card"
            style={{ padding: 22 }}
            intensity={6}
            lift={-4}
          >
            <div className="feature-clay-icon" style={{ marginBottom: 12 }}>
              {card.icon}
            </div>
            <h4
              style={{
                fontFamily: "Plus Jakarta Sans, sans-serif",
                fontSize: 16,
                fontWeight: 700,
              }}
            >
              {card.title}
            </h4>
            <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginTop: 6 }}>
              {card.text}
            </p>
          </Tilt3DCard>
        ))}
      </div>
    </motion.div>
  );
}

/**
 * Settings & User Profile View with Live 13-Color-Palette Theme Selector
 */
export function SettingsProfileView({
  theme,
  onToggleTheme,
  selectedLanguage,
  palette,
  onSelectPalette,
  visionProvider = "gemini",
  onSelectVisionProvider,
  backendHealth = null,
}) {
  const activePaletteMeta =
    COLOR_PALETTES.find((p) => p.id === palette) || COLOR_PALETTES[0];
  const activeEngineMeta =
    VISION_PROVIDERS.find((p) => p.id === visionProvider) || VISION_PROVIDERS[0];

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <img
            src={avatar3d}
            alt="Alex Carter 3D portrait"
            style={{
              width: 68,
              height: 68,
              borderRadius: "50%",
              objectFit: "cover",
              border: "3px solid var(--surface)",
              boxShadow: "var(--clay-shadow)",
            }}
          />
          <div>
            <h2>Alex Carter — Settings</h2>
            <p>
              AI Engine: <strong>{activeEngineMeta.shortLabel}</strong> • Theme:{" "}
              <strong>{activePaletteMeta.name}</strong> (
              {theme === "light" ? "Light Mode" : "Dark Mode"}) • Language:{" "}
              {selectedLanguage?.name}
            </p>
          </div>
        </div>

        {palette !== DEFAULT_PALETTE && (
          <motion.button
            type="button"
            className="btn-clay-secondary"
            onClick={() => onSelectPalette(DEFAULT_PALETTE)}
            whileHover={{ y: -2 }}
            whileTap={{ scale: 0.96 }}
          >
            <RotateCcw size={14} />
            <span>Reset to Default</span>
          </motion.button>
        )}
      </div>

      {/* Gemini Vision configuration */}
      <div className="clay-card report-panel">
        <div className="card-header-row" style={{ marginBottom: 14 }}>
          <div className="card-title-group">
            <div
              style={{
                width: 36,
                height: 36,
                borderRadius: 12,
                background: "var(--surface-soft)",
                color: "var(--terracotta)",
                display: "grid",
                placeItems: "center",
              }}
            >
              <Cpu size={19} />
            </div>
            <div>
              <h3>Google Gemini Vision AI</h3>
              <p style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                Documents are analyzed visually by Gemini. No OCR engine or alternate document-analysis provider is used.
              </p>
            </div>
          </div>

          <span className="mint-pill">{activeEngineMeta.shortLabel}</span>
        </div>

        <div className="palette-grid-settings">
          {VISION_PROVIDERS.map((engine) => {
            const isSelected = visionProvider === engine.id;
            const isReady = backendHealth?.available_providers
              ? Boolean(backendHealth.available_providers[engine.id])
              : null;

            return (
              <motion.button
                key={engine.id}
                type="button"
                className={`palette-theme-card ${
                  isSelected ? "is-selected" : ""
                }`}
                onClick={() => onSelectVisionProvider?.(engine.id)}
                whileHover={{ y: -3, scale: 1.01 }}
                whileTap={{ scale: 0.97 }}
                aria-pressed={isSelected}
              >
                <div className="palette-card-top">
                  <span className="palette-code-num">{engine.code}</span>
                  <div className="palette-badges-row">
                    <span
                      className={
                        isSelected
                          ? "mint-pill"
                          : isReady === false
                            ? "palette-rec-pill"
                            : "mint-pill"
                      }
                    >
                      {isReady === null
                        ? engine.badge
                        : isReady
                          ? "Ready"
                          : "Setup Needed"}
                    </span>
                    {isSelected && (
                      <motion.span
                        className="palette-active-check"
                        initial={{ scale: 0 }}
                        animate={{ scale: 1 }}
                        transition={{ type: "spring", stiffness: 420, damping: 20 }}
                      >
                        <Check size={12} strokeWidth={3} />
                      </motion.span>
                    )}
                  </div>
                </div>

                <div className="palette-card-title">{engine.name}</div>
                <div className="palette-card-desc">{engine.description}</div>
              </motion.button>
            );
          })}
        </div>

      </div>

      {/* 13 Color Theme Palettes Picker */}
      <div className="clay-card report-panel">
        <div className="card-header-row" style={{ marginBottom: 14 }}>
          <div className="card-title-group">
            <div
              style={{
                width: 36,
                height: 36,
                borderRadius: 12,
                background: "var(--surface-soft)",
                color: "var(--terracotta)",
                display: "grid",
                placeItems: "center",
              }}
            >
              <Palette size={19} />
            </div>
            <div>
              <h3>Dashboard Color Palettes (Default + 13 Themes)</h3>
              <p style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                Click any palette below to change the entire website&apos;s
                colors instantly while keeping the layout unchanged.
              </p>
            </div>
          </div>

          <span className="mint-pill">{activePaletteMeta.name}</span>
        </div>

        <div className="palette-grid-settings">
          {COLOR_PALETTES.map((item, idx) => {
            const isSelected = palette === item.id;
            return (
              <motion.button
                key={item.id}
                type="button"
                className={`palette-theme-card ${
                  isSelected ? "is-selected" : ""
                }`}
                onClick={() => onSelectPalette(item.id)}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: idx * 0.025 }}
                whileHover={{ y: -4, scale: 1.015 }}
                whileTap={{ scale: 0.97 }}
                aria-pressed={isSelected}
              >
                <div className="palette-card-top">
                  <span className="palette-code-num">{item.code}</span>
                  <div className="palette-badges-row">
                    {item.badge && (
                      <span
                        className={
                          item.id === DEFAULT_PALETTE
                            ? "mint-pill"
                            : "palette-rec-pill"
                        }
                      >
                        {item.badge}
                      </span>
                    )}
                    {isSelected && (
                      <motion.span
                        className="palette-active-check"
                        initial={{ scale: 0 }}
                        animate={{ scale: 1 }}
                        transition={{ type: "spring", stiffness: 420, damping: 20 }}
                      >
                        <Check size={12} strokeWidth={3} />
                      </motion.span>
                    )}
                  </div>
                </div>

                <div className="palette-swatches-row">
                  {item.swatches.map((hex) => (
                    <span
                      key={hex}
                      className="palette-swatch-circle"
                      style={{ backgroundColor: hex }}
                      title={hex}
                    />
                  ))}
                </div>

                <div className="palette-card-title">{item.name}</div>
                <div className="palette-card-desc">{item.description}</div>
              </motion.button>
            );
          })}
        </div>
      </div>

      <div className="report-split-grid">
        <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-3}>
          <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif", marginBottom: 12 }}>
            Appearance Mode
          </h3>
          <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginBottom: 16 }}>
            Toggle between Light Mode and Dark Mode — works seamlessly with all
            13 color palettes above.
          </p>
          <button
            type="button"
            className="btn-clay-primary"
            onClick={onToggleTheme}
          >
            {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
            <span>
              Switch to {theme === "light" ? "Dark" : "Light"} Mode
            </span>
          </button>
        </Tilt3DCard>

        <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-3}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <HelpCircle size={18} style={{ color: "var(--emerald)" }} />
            <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif" }}>
              FastAPI Connection Info
            </h3>
          </div>
          <p style={{ fontSize: 13.5, color: "var(--text-secondary)" }}>
            Connected API: <code>{getApiBaseUrl()}</code> • Selected Engine:{" "}
            <strong>{activeEngineMeta.name}</strong>
            {backendHealth
              ? ` • Backend Default: ${backendHealth.vision_provider} (${backendHealth.vision_model})`
              : " • Start uvicorn on port 8000 if offline."}
          </p>
        </Tilt3DCard>
      </div>
    </motion.div>
  );
}
