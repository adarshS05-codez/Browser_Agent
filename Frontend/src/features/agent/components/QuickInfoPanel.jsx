import React, { useState } from "react";
import { ChevronDown, ChevronUp, ExternalLink, Search } from "lucide-react";
import { useTask } from "../../../context/TaskContext";
import { quickAskApi } from "../services/agent.api";

/**
 * Categorized, context-aware Suggestions & Quick Ask panel (never hardcoded).
 */
export default function QuickInfoPanel({ onRunSuggestion, compact = false }) {
  const { suggestions, setSuggestions } = useTask();
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [error, setError] = useState("");

  const handleSearch = async (e) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed || loading) return;

    setLoading(true);
    setError("");
    try {
      const res = await quickAskApi(trimmed);
      setAnswer(res.answer || "");
      if (Array.isArray(res.suggestions) && res.suggestions.length > 0) {
        setSuggestions(res.suggestions);
      }
      setQuery("");
    } catch (err) {
      setError(err.response?.data?.detail || "Could not fetch answer.");
    } finally {
      setLoading(false);
    }
  };

  const visibleSuggestions = showAll ? suggestions : suggestions.slice(0, 2);

  return (
    <div className={`studio-card info-panel ${compact ? "compact" : ""}`}>
      <div className="section-label-row">
        <span className="section-label">SUGGESTIONS &amp; QUICK ASK</span>
        <span className="section-hint">Only when relevant</span>
      </div>

      {visibleSuggestions.length > 0 && (
        <div className="suggestions-list">
          {visibleSuggestions.map((item, idx) => (
            <button
              key={idx}
              type="button"
              className="suggestion-card"
              onClick={() => onRunSuggestion && onRunSuggestion(item.command || item.title)}
            >
              <span className="suggestion-cat">{item.category || "NEXT STEP"}</span>
              <strong className="suggestion-title">{item.title}</strong>
              {item.subtitle && (
                <span className="suggestion-sub">{item.subtitle}</span>
              )}
            </button>
          ))}
          {suggestions.length > 2 && (
            <button
              type="button"
              className="show-more-btn"
              onClick={() => setShowAll((s) => !s)}
            >
              <span>{showAll ? "Show fewer suggestions" : "Show more suggestions"}</span>
              {showAll ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
            </button>
          )}
        </div>
      )}

      <div className="quick-ask-block">
        <span className="quick-ask-label">ASK ABOUT THIS TASK</span>
        <form className="quick-search-row" onSubmit={handleSearch}>
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask something about these results..."
          />
          <button
            type="submit"
            className="studio-icon-btn"
            disabled={loading || !query.trim()}
            title="Ask"
          >
            <Search size={14} />
          </button>
        </form>
      </div>

      {error && <p className="log-error">{error}</p>}

      {answer && (
        <div className="info-answer-box">
          <p>{answer}</p>
        </div>
      )}

      {compact && (
        <a
          className="open-workspace-link"
          href="http://localhost:5173/agent"
          target="_blank"
          rel="noreferrer"
        >
          <span>Open full workspace</span>
          <ExternalLink size={12} />
        </a>
      )}
    </div>
  );
}
