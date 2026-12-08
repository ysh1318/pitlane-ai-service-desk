import React, { useState, useEffect } from 'react';
import { LandingPage } from './components/LandingPage';
import { Cockpit } from './components/Cockpit';

export default function App() {
  const [route, setRoute] = useState<'landing' | 'cockpit'>(() =>
    window.location.pathname.startsWith('/app') ? 'cockpit' : 'landing'
  );

  useEffect(() => {
    const onPopState = () => {
      setRoute(window.location.pathname.startsWith('/app') ? 'cockpit' : 'landing');
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const navigate = (target: 'landing' | 'cockpit') => {
    const nextPath = target === 'cockpit' ? '/app' : '/';
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, '', nextPath);
    }
    setRoute(target);
  };

  if (route === 'cockpit') {
    return <Cockpit onBackToLanding={() => navigate('landing')} />;
  }

  return <LandingPage onOpenCockpit={() => navigate('cockpit')} />;
}
