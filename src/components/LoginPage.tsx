import React, { useState } from 'react';
import * as Icon from 'lucide-react';
import { api, saveSession } from '../api';
import type { AuthUser, Role } from '../types';

const DEMO_CARDS: { role: Role; label: string; username: string; password: string; desc: string }[] = [
  {
    role: 'REGIONAL_MANAGER',
    label: 'Hududiy menejer',
    username: 'manager',
    password: 'Manager123!',
    desc: 'Murojaatlar, fuqarolar, AI tahlil va tasdiqlash so‘rovlari',
  },
  {
    role: 'OPERATOR',
    label: 'Operator (1 ta o‘rin)',
    username: 'operator',
    password: 'Operator123!',
    desc: 'Kiruvchi qo‘ng‘iroqlar, faol qo‘ng‘iroq boshqaruvi va izohlar',
  },
  {
    role: 'DIRECTOR',
    label: 'Direktor',
    username: 'director',
    password: 'Director123!',
    desc: 'Rahbar bosh sahifasi, tasdiqlash markazi va monitoring',
  },
];

export function LoginPage({ onSuccess }: { onSuccess: (user: AuthUser) => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError('Login va parolni kiriting');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const res = await api.login(username.trim(), password);
      saveSession(res.access_token, res.refresh_token, res.user);
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kirishda xatolik yuz berdi');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-shell">
      <div className="login-card">
        <div className="login-left">
          <div className="brand login-brand">
            <div className="logo">U</div>
            <span>
              UzBridge <b>AI</b>
            </span>
          </div>
          <h1>Iste’molchilar murojaatlarini boshqarish platformasi</h1>
          <p className="login-lead">
            Sun’iy intellekt qo‘ng‘iroq markazi, PDF hujjatlashtirish va ko‘p bosqichli rahbar tasdiqlash tizimi.
          </p>

          <form onSubmit={handleSubmit} className="login-form">
            <label>
              Foydalanuvchi nomi (Login)
              <div className="input-wrap">
                <Icon.User size={17} />
                <input
                  type="text"
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Masalan: manager"
                  disabled={loading}
                />
              </div>
            </label>

            <label>
              Parol
              <div className="input-wrap">
                <Icon.Lock size={17} />
                <input
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Parolingizni kiriting"
                  disabled={loading}
                />
                <button
                  type="button"
                  className="eye-btn"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label="Parolni ko‘rsatish"
                >
                  {showPassword ? <Icon.EyeOff size={17} /> : <Icon.Eye size={17} />}
                </button>
              </div>
            </label>

            {error && (
              <div className="api-error" role="alert">
                <Icon.AlertCircle size={16} />
                <span>{error}</span>
              </div>
            )}

            <button type="submit" className="primary login-submit" disabled={loading}>
              {loading ? (
                <>
                  <Icon.Loader2 size={17} className="spin" /> Kirilmoqda...
                </>
              ) : (
                <>
                  <Icon.LogIn size={17} /> Tizimga kirish
                </>
              )}
            </button>
          </form>
        </div>

        <aside className="login-demo-panel">
          <div className="demo-badge-title">
            <span className="demo">
              <i /> DEMO
            </span>
            <small>Vaqtinchalik sinov hisoblari</small>
          </div>
          <h3>Rollar bo‘yicha kirish ma’lumotlari</h3>
          <p className="muted">
            Ochiq ro‘yxatdan o‘tish mavjud emas. Quyidagi uchta biznes rolidan biri bilan tizimga kiring:
          </p>
          <div className="demo-cards">
            {DEMO_CARDS.map((card) => (
              <div className="demo-cred-card" key={card.role}>
                <div className="demo-cred-head">
                  <strong>{card.label}</strong>
                  <span className="role-pill">{card.role}</span>
                </div>
                <p>{card.desc}</p>
                <div className="demo-cred-row">
                  <code>
                    {card.username} / {card.password}
                  </code>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => {
                      setUsername(card.username);
                      setPassword(card.password);
                      setError('');
                    }}
                  >
                    To‘ldirish
                  </button>
                </div>
              </div>
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}
