import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  FileCheck,
  FolderOpen,
  KeyRound,
  Lock,
  LogIn,
  LogOut,
  MessageSquareText,
  Shield,
  UserPlus,
  Users,
} from 'lucide-react';
import { api, getAuthToken, setAuthToken } from './services/api';
import QueryRagTab from './components/QueryRagTab';
import AuthModal from './components/AuthModal';

const KnowledgeBaseTab = lazy(() => import('./components/KnowledgeBaseTab'));
const PersonaEngineTab = lazy(() => import('./components/PersonaEngineTab'));
const ComplianceTab = lazy(() => import('./components/ComplianceTab'));
const ApiKeysTab = lazy(() => import('./components/ApiKeysTab'));
const QaVerifierTab = lazy(() => import('./components/QaVerifierTab'));
const EvaluationTab = lazy(() => import('./components/EvaluationTab'));

const TABS = [
  { id: 'query', slug: 'query', label: 'Query with RAG', icon: MessageSquareText, adminOnly: false },
  { id: 'knowledge', slug: 'knowledge-base', label: 'Knowledge Base', icon: FolderOpen, adminOnly: true },
  { id: 'persona', slug: 'personas', label: 'Persona Engine', icon: Users, adminOnly: true },
  { id: 'compliance', slug: 'compliance', label: 'Compliance', icon: Shield, adminOnly: true },
  { id: 'apikeys', slug: 'api-keys', label: 'API Keys', icon: KeyRound, adminOnly: true },
  { id: 'qa', slug: 'qa-verifier', label: 'QA Verifier & Corrector', icon: FileCheck, adminOnly: true },
  { id: 'eval', slug: 'evaluation', label: 'Evaluation & Metrics', icon: BarChart3, adminOnly: false },
];

function parseRouteFromPath(pathname) {
  const clean = (pathname || '/').replace(/\/+$/, '') || '/';
  const parts = clean.split('/').filter(Boolean);
  // Support /finbase/<tab-slug>/<optional-category-slug> or /<tab-slug>
  const offset = parts[0] === 'finbase' ? 1 : 0;
  const tabSlug = parts[offset] || 'query';
  const subSlug = parts[offset + 1] || '';
  const matched = TABS.find((t) => t.slug === tabSlug) || TABS[0];
  return { tabId: matched.id, subSlug };
}

export default function App() {
  const initialRoute = parseRouteFromPath(window.location.pathname);
  const [activeTab, setActiveTab] = useState(initialRoute.tabId);
  const [routeSubSlug, setRouteSubSlug] = useState(initialRoute.subSlug);

  const [currentUser, setCurrentUser] = useState(null);
  const [authModal, setAuthModal] = useState({ open: false, mode: 'login' });

  const [categories, setCategories] = useState([]);
  const [personas, setPersonas] = useState([]);
  const [complianceProfiles, setComplianceProfiles] = useState([]);
  const [akmStatus, setAkmStatus] = useState(null);
  const [qaTargetCatId, setQaTargetCatId] = useState('');
  const [bootError, setBootError] = useState('');

  const navigateTo = useCallback((tabId, subSlug = '') => {
    const tab = TABS.find((t) => t.id === tabId) || TABS[0];
    setActiveTab(tab.id);
    setRouteSubSlug(subSlug);
    const nextUrl = subSlug ? `/finbase/${tab.slug}/${subSlug}` : `/finbase/${tab.slug}`;
    if (window.location.pathname !== nextUrl) {
      window.history.pushState({ tabId: tab.id, subSlug }, '', nextUrl);
    }
    document.title = `${tab.label} | FinBase RAG Studio`;
  }, []);

  useEffect(() => {
    const onPopState = () => {
      const parsed = parseRouteFromPath(window.location.pathname);
      setActiveTab(parsed.tabId);
      setRouteSubSlug(parsed.subSlug);
    };
    window.addEventListener('popstate', onPopState);
    // Normalize initial root path to slug URL
    if (window.location.pathname === '/' || window.location.pathname === '/finbase') {
      window.history.replaceState({ tabId: initialRoute.tabId, subSlug: '' }, '', '/finbase/query');
    }
    return () => window.removeEventListener('popstate', onPopState);
  }, [initialRoute.tabId]);

  const refreshAll = useCallback(async () => {
    try {
      const [catRes, perRes, compRes, akmRes] = await Promise.all([
        api.listCategories(),
        api.listPersonas(),
        api.listCompliance(),
        api.getAkmStatus(),
      ]);
      setCategories(catRes.categories || []);
      setPersonas(perRes.personas || []);
      setComplianceProfiles(compRes.profiles || []);
      setAkmStatus(akmRes);
      setBootError('');
    } catch (err) {
      setBootError(`Cannot reach FinBase RAG backend API: ${err.message}`);
    }
  }, []);

  useEffect(() => {
    const token = getAuthToken();
    if (token) {
      api
        .getMe()
        .then((res) => setCurrentUser(res.user))
        .catch(() => {
          setAuthToken('');
          setCurrentUser(null);
        })
        .finally(refreshAll);
    } else {
      refreshAll();
    }
  }, [refreshAll]);

  useEffect(() => {
    if (routeSubSlug && categories.length > 0 && activeTab === 'qa') {
      const matched = categories.find((c) => c.slug === routeSubSlug || c.id === routeSubSlug);
      if (matched) setQaTargetCatId(matched.id);
    }
  }, [routeSubSlug, categories, activeTab]);

  const handleOpenQaForCategory = (catId) => {
    const cat = categories.find((c) => c.id === catId);
    setQaTargetCatId(catId);
    navigateTo('qa', cat?.slug || '');
  };

  const handleLogout = () => {
    setAuthToken('');
    setCurrentUser(null);
    refreshAll();
    if (TABS.find((t) => t.id === activeTab)?.adminOnly) {
      navigateTo('query');
    }
  };

  const handleAuthenticated = async (user) => {
    setCurrentUser(user);
    try {
      const catRes = await api.listCategories();
      setCategories(catRes.categories || []);
    } catch {
      refreshAll();
    }
  };

  const visibleTabs = TABS.filter((t) => !t.adminOnly || currentUser?.role === 'admin');
  const activeTabDef = TABS.find((t) => t.id === activeTab) || TABS[0];
  const isAuthorizedForTab = !activeTabDef.adminOnly || currentUser?.role === 'admin';

  const handleTabKeyDown = (e, idx) => {
    let nextIdx = null;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % visibleTabs.length;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + visibleTabs.length) % visibleTabs.length;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = visibleTabs.length - 1;
    if (nextIdx !== null) {
      e.preventDefault();
      const targetTab = visibleTabs[nextIdx];
      navigateTo(targetTab.id);
      document.getElementById(`tab-${targetTab.id}`)?.focus();
    }
  };

  return (
    <div className="app-shell">
      <header className="top-header">
        <div className="header-inner">
          <div className="brand-bar">
            <a
              href="/finbase/query"
              className="brand-title"
              onClick={(e) => {
                e.preventDefault();
                navigateTo('query');
              }}
            >
              <div className="brand-logo" aria-hidden="true">FB</div>
              <div>
                <h1 className="brand-heading">
                  FinBase <span>RAG Studio</span>
                </h1>
                <p className="brand-subtitle">
                  Grounded Financial Intelligence • LangChain + Hybrid Vector/BM25
                </p>
              </div>
            </a>

            <div className="header-actions">
              <span className={`status-pill ${akmStatus?.akm_connected ? 'connected' : 'warning'}`}>
                <span className="status-dot" />
                {akmStatus?.akm_connected
                  ? `AKM: Active (${akmStatus.default_provider?.toUpperCase()})`
                  : 'AKM: Key Needed'}
              </span>

              {currentUser ? (
                <>
                  <span className="status-pill connected">
                    Role: {currentUser.role.toUpperCase()}
                  </span>
                  <button type="button" className="btn btn-outline btn-sm" onClick={handleLogout}>
                    <LogOut size={14} aria-hidden="true" />
                    Logout ({currentUser.username})
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => setAuthModal({ open: true, mode: 'login' })}
                  >
                    <LogIn size={14} aria-hidden="true" />
                    Login
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => setAuthModal({ open: true, mode: 'signup' })}
                  >
                    <UserPlus size={14} aria-hidden="true" />
                    Sign Up
                  </button>
                </>
              )}
            </div>
          </div>

          <nav aria-label="Primary Workspace Sections">
            <div className="tablist" role="tablist" aria-label="FinBase RAG Studio Tabs">
              {visibleTabs.map((t, idx) => {
                const Icon = t.icon;
                const isSelected = activeTab === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    role="tab"
                    id={`tab-${t.id}`}
                    aria-selected={isSelected}
                    tabIndex={isSelected ? 0 : -1}
                    className="tab-btn"
                    onClick={() => navigateTo(t.id)}
                    onKeyDown={(e) => handleTabKeyDown(e, idx)}
                  >
                    <Icon size={17} aria-hidden="true" />
                    <span>{t.label}</span>
                  </button>
                );
              })}
            </div>
          </nav>
        </div>
      </header>

      <main className="main-content">
        {bootError ? (
          <div className="alert alert-error" role="alert">
            <span>{bootError}</span>
            <button type="button" className="btn btn-outline btn-sm" onClick={refreshAll}>
              Retry
            </button>
          </div>
        ) : null}

        {!isAuthorizedForTab ? (
          <section className="card" aria-label="Admin Authorization Required">
            <div className="rag-hero" style={{ marginBottom: 0 }}>
              <div className="eyebrow-pill">
                <Lock size={13} aria-hidden="true" />
                Protected Governance Route (/finbase/{activeTabDef.slug})
              </div>
              <h2 className="editorial-title">
                Administrator access <em>required</em>.
              </h2>
              <p style={{ color: 'var(--text-muted)', marginTop: '0.6rem', maxWidth: '58ch' }}>
                Managing Knowledge Base categories, Personas, Compliance Rules, AKM API Keys, and QA Corrections requires an authenticated Administrator session.
              </p>
              <div className="btn-row" style={{ marginTop: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setAuthModal({ open: true, mode: 'login' })}
                >
                  <LogIn size={16} aria-hidden="true" />
                  Sign In as Administrator
                </button>
                <button type="button" className="btn btn-outline" onClick={() => navigateTo('query')}>
                  Back to Query with RAG
                </button>
              </div>
            </div>
          </section>
        ) : (
          <>
            <div role="tabpanel" aria-labelledby="tab-query" hidden={activeTab !== 'query'}>
              <QueryRagTab
                categories={categories}
                personas={personas}
                complianceProfiles={complianceProfiles}
                akmStatus={akmStatus}
                currentUser={currentUser}
                onGoToApiKeys={() => navigateTo('apikeys')}
                onOpenAuth={(mode = 'login') => setAuthModal({ open: true, mode })}
              />
            </div>

            <Suspense
              fallback={
                <div className="card" role="status">
                  Loading workspace module...
                </div>
              }
            >
              {currentUser?.role === 'admin' ? (
                <>
                  <div role="tabpanel" aria-labelledby="tab-knowledge" hidden={activeTab !== 'knowledge'}>
                    {activeTab === 'knowledge' ? (
                      <KnowledgeBaseTab
                        categories={categories}
                        personas={personas}
                        complianceProfiles={complianceProfiles}
                        onRefresh={refreshAll}
                        onOpenQaWithCategory={handleOpenQaForCategory}
                      />
                    ) : null}
                  </div>

                  <div role="tabpanel" aria-labelledby="tab-persona" hidden={activeTab !== 'persona'}>
                    {activeTab === 'persona' ? (
                      <PersonaEngineTab personas={personas} onRefresh={refreshAll} />
                    ) : null}
                  </div>

                  <div role="tabpanel" aria-labelledby="tab-compliance" hidden={activeTab !== 'compliance'}>
                    {activeTab === 'compliance' ? (
                      <ComplianceTab complianceProfiles={complianceProfiles} onRefresh={refreshAll} />
                    ) : null}
                  </div>

                  <div role="tabpanel" aria-labelledby="tab-apikeys" hidden={activeTab !== 'apikeys'}>
                    {activeTab === 'apikeys' ? (
                      <ApiKeysTab akmStatus={akmStatus} onRefreshAkm={refreshAll} />
                    ) : null}
                  </div>

                  <div role="tabpanel" aria-labelledby="tab-qa" hidden={activeTab !== 'qa'}>
                    {activeTab === 'qa' ? (
                      <QaVerifierTab
                        categories={categories}
                        akmStatus={akmStatus}
                        initialCategoryId={qaTargetCatId}
                        onRefreshCategories={refreshAll}
                        onGoToApiKeys={() => navigateTo('apikeys')}
                      />
                    ) : null}
                  </div>
                </>
              ) : null}

              <div role="tabpanel" aria-labelledby="tab-eval" hidden={activeTab !== 'eval'}>
                {activeTab === 'eval' ? (
                  <EvaluationTab akmStatus={akmStatus} isAdmin={currentUser?.role === 'admin'} />
                ) : null}
              </div>
            </Suspense>
          </>
        )}
      </main>

      <footer className="app-footer">
        <div className="footer-inner">
          <div className="footer-compact-row">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
              <h2 className="footer-brand">FinBase RAG Studio</h2>
              <span style={{ fontSize: '0.78rem', color: '#a1a1aa' }}>
                LangChain • ChromaDB + BM25 • Grounded Citations
              </span>
            </div>

            <nav className="footer-nav" aria-label="Footer Quick Links">
              <button type="button" className="footer-link-btn" onClick={() => navigateTo('query')}>
                Query with RAG
              </button>
              <button type="button" className="footer-link-btn" onClick={() => navigateTo('eval')}>
                Evaluation
              </button>
              <button type="button" className="footer-link-btn" onClick={() => navigateTo('knowledge')}>
                Knowledge Base
              </button>
              <button type="button" className="footer-link-btn" onClick={() => navigateTo('qa')}>
                QA Corrector
              </button>
              <button
                type="button"
                className="footer-link-btn"
                onClick={() => setAuthModal({ open: true, mode: 'login' })}
              >
                Portal Login
              </button>
            </nav>
          </div>

          <div className="footer-bottom">
            <span>© 2026 FinBase RAG Studio. All rights reserved.</span>
            <span>Zero-Hallucination Financial RAG &amp; Governance</span>
          </div>
        </div>
      </footer>

      <AuthModal
        open={authModal.open}
        initialMode={authModal.mode}
        onClose={() => setAuthModal((p) => ({ ...p, open: false }))}
        onAuthenticated={handleAuthenticated}
      />
    </div>
  );
}
