import React, { useState } from "react";
import { CheckCircle2, Circle, Eye, EyeOff } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import PisukeLogo from "../../../components/common/PisukeLogo";
import { useAuth } from "../../../context/AuthContext";
import { signupApi } from "../services/auth.api";
import "../auth.scss";

export default function Signup() {
  const { loginSuccess } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const hasMinLength = password.length >= 8;
  const hasNumber = /\d/.test(password);
  const passwordValid = hasMinLength && hasNumber;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!passwordValid) {
      setError("Password must be at least 8 characters and contain a number.");
      return;
    }
    if (!agreed) {
      setError("Please accept the Terms & Privacy Policy to continue.");
      return;
    }
    setLoading(true);
    try {
      const data = await signupApi({ full_name: fullName, email, password });
      loginSuccess(data);
      navigate("/agent");
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (Array.isArray(detail) && detail[0]?.msg) {
        setError(detail[0].msg);
      } else {
        setError(detail || "Signup failed");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-split-shell">
        <div className="auth-visual-panel">
          <div className="auth-starfield" />

          <div className="auth-visual-top">
            <PisukeLogo size={32} />
            <span className="visual-brand-name">PISUKE AI</span>
          </div>

          <div className="auth-visual-center">
            <h2>Automate Your Browser with Intelligent AI</h2>
            <div className="cosmic-orb-wrap">
              <div className="cosmic-orbit-ring" />
              <div className="cosmic-planet" />
            </div>
          </div>

          <div className="auth-visual-footer">
            <span>Multi-Tab Control</span>
            <span>Search &amp; Ask</span>
            <span>Voice Assistant</span>
          </div>
        </div>

        <div className="auth-form-panel">
          <div className="auth-card-header">
            <h1>Join Now for Success</h1>
            <p>Create your Pisuke AI workspace account</p>
          </div>

          <form onSubmit={handleSubmit} className="auth-form">
            {error && <div className="auth-error">{error}</div>}

            <div className="auth-field">
              <label htmlFor="signup-name">Name*</label>
              <div className="auth-input-wrap">
                <input
                  id="signup-name"
                  type="text"
                  placeholder="Adarsh Soni"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="auth-field">
              <label htmlFor="signup-email">Email*</label>
              <div className="auth-input-wrap">
                <input
                  id="signup-email"
                  type="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="auth-field">
              <label htmlFor="signup-password">Password*</label>
              <div className="auth-input-wrap">
                <input
                  id="signup-password"
                  type={showPassword ? "text" : "password"}
                  placeholder="Create a strong password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  className="eye-toggle-btn"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div className="password-rules">
              <span className="rules-caption">Your password needs to include:</span>
              <div className={`rule-item ${hasNumber ? "valid" : ""}`}>
                {hasNumber ? <CheckCircle2 size={14} /> : <Circle size={14} />}
                <span>Must contain one number</span>
              </div>
              <div className={`rule-item ${hasMinLength ? "valid" : ""}`}>
                {hasMinLength ? <CheckCircle2 size={14} /> : <Circle size={14} />}
                <span>Min 8 characters</span>
              </div>
            </div>

            <label className="auth-terms-row">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
              />
              <span>I agree to the Terms &amp; Privacy Policy</span>
            </label>

            <button
              type="submit"
              className="auth-submit-btn"
              disabled={loading || !passwordValid || !agreed}
            >
              {loading ? "Creating account..." : "Sign Me Up!"}
            </button>
          </form>

          <p className="auth-switch">
            Already have an account? <Link to="/login">Log in</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
