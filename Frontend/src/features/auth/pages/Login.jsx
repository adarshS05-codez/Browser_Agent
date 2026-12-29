import React, { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import PisukeLogo from "../../../components/common/PisukeLogo";
import { useAuth } from "../../../context/AuthContext";
import { loginApi } from "../services/auth.api";
import "../auth.scss";

export default function Login() {
  const { loginSuccess } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const data = await loginApi({ email, password });
      loginSuccess(data);
      navigate("/agent");
    } catch (err) {
      setError(err.response?.data?.detail || "Invalid credentials");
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
            <h1>Welcome Back</h1>
            <p>Sign in to your Pisuke AI browser workspace</p>
          </div>

          <form onSubmit={handleSubmit} className="auth-form">
            {error && <div className="auth-error">{error}</div>}

            <div className="auth-field">
              <label htmlFor="login-email">Email*</label>
              <div className="auth-input-wrap">
                <input
                  id="login-email"
                  type="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="auth-field">
              <label htmlFor="login-password">Password*</label>
              <div className="auth-input-wrap">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  placeholder="Enter your password"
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

            <button
              type="submit"
              className="auth-submit-btn"
              disabled={loading}
            >
              {loading ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <p className="auth-switch">
            Don&apos;t have an account? <Link to="/signup">Create account</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
