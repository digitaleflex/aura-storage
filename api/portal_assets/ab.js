(function () {
  "use strict";
  var KEY = "aura_ab_variant";
  function getVariant() {
    var match = document.cookie.match(/(?:^|;\s*)aura_ab_variant=([ab])(?:;|$)/);
    if (match && (match[1] === "a" || match[1] === "b")) return match[1];
    var variant = Math.random() < 0.5 ? "a" : "b";
    var secure = location.protocol === "https:" ? "; Secure" : "";
    document.cookie = KEY + "=" + variant + "; path=/; max-age=2592000; SameSite=Lax" + secure;
    return variant;
  }
  var variant = getVariant();
  document.documentElement.setAttribute("data-ab-variant", variant);
  var nodes = document.querySelectorAll("[data-ab-variant]");
  for (var i = 0; i < nodes.length; i++) {
    nodes[i].hidden = nodes[i].getAttribute("data-ab-variant") !== variant;
  }
  function beacon() {
    try {
      var url = "/api/public/ab/view?variant=" + encodeURIComponent(variant);
      if (navigator.sendBeacon) {
        navigator.sendBeacon(url);
      } else {
        fetch(url, { method: "POST", keepalive: true, credentials: "omit" });
      }
    } catch (e) { /* measurement must never break the page */ }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", beacon, { once: true });
  } else {
    beacon();
  }
})();