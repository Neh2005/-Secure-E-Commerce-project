// static/js/analytics.js
(function(){
  // Example: send a lightweight beacon to your analytics endpoint if you add one later
  try {
    const payload = { path: location.pathname, ts: Date.now() };
    navigator.sendBeacon && navigator.sendBeacon('/analytics-beacon', JSON.stringify(payload));
    // Or integrate a third-party analytics SDK here (only after user consent).
  } catch(_) {}
})();
