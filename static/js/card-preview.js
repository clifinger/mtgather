(function () {
  var box = document.getElementById("card-preview");
  if (!box) return;
  var img = box.querySelector("img");
  var raf = 0;
  var px = 0;
  var py = 0;

  function place() {
    var w = box.offsetWidth || 320;
    var h = box.offsetHeight || 440;
    var pad = 16;
    var left = px + 24;
    var top = py - h / 2;
    if (left + w + pad > window.innerWidth) left = px - w - 24;
    if (left < pad) left = pad;
    if (top < pad) top = pad;
    if (top + h + pad > window.innerHeight) top = window.innerHeight - h - pad;
    box.style.transform = "translate(" + Math.round(left) + "px," + Math.round(top) + "px)";
  }

  function show(ref) {
    img.src = ref.getAttribute("data-img");
    img.alt = ref.textContent.trim();
    box.classList.add("is-on");
    place();
  }

  function hide() {
    box.classList.remove("is-on");
    img.removeAttribute("src");
  }

  document.addEventListener("mouseover", function (event) {
    var ref = event.target.closest ? event.target.closest(".card-ref") : null;
    if (!ref || !ref.getAttribute("data-img")) return;
    px = event.clientX;
    py = event.clientY;
    show(ref);
  });

  document.addEventListener("mousemove", function (event) {
    px = event.clientX;
    py = event.clientY;
    if (!box.classList.contains("is-on")) return;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(place);
  });

  document.addEventListener("mouseout", function (event) {
    var from = event.target.closest ? event.target.closest(".card-ref") : null;
    if (!from) return;
    var to = event.relatedTarget && event.relatedTarget.closest
      ? event.relatedTarget.closest(".card-ref")
      : null;
    if (to === from) return;
    hide();
  });

  document.addEventListener("focusin", function (event) {
    var ref = event.target.closest ? event.target.closest(".card-ref") : null;
    if (!ref || !ref.getAttribute("data-img")) return;
    var rect = ref.getBoundingClientRect();
    px = rect.left + rect.width / 2;
    py = rect.top + rect.height / 2;
    show(ref);
  });

  document.addEventListener("focusout", hide);
  window.addEventListener("scroll", hide, true);

  function warm() {
    var urls = [];
    var seen = {};
    var nodes = document.querySelectorAll("[data-img]");
    for (var i = 0; i < nodes.length; i++) {
      var url = nodes[i].getAttribute("data-img");
      if (url && !seen[url]) {
        seen[url] = true;
        urls.push(url);
      }
    }
    if (!urls.length) return;
    var index = 0;
    var cache = [];
    function next() {
      if (index >= urls.length) return;
      var image = new Image();
      image.decoding = "async";
      image.src = urls[index++];
      cache.push(image);
      schedule();
    }
    function schedule() {
      if (window.requestIdleCallback) {
        requestIdleCallback(next, { timeout: 400 });
      } else {
        setTimeout(next, 120);
      }
    }
    next();
  }

  if (document.readyState === "complete") {
    warm();
  } else {
    window.addEventListener("load", warm);
  }

})();
