"use strict";
/*
 * TidyFolder website – progressive enhancement only.
 * Every page works without this file: navigation, FAQ and downloads are plain HTML.
 */
(function () {
  var root = document.documentElement;

  /* Theme: follow the system until the visitor picks one. */
  var STORAGE_KEY = "tidyfolder-theme";

  function storedTheme() {
    try {
      var value = window.localStorage.getItem(STORAGE_KEY);
      return value === "light" || value === "dark" ? value : null;
    } catch (error) {
      return null;
    }
  }

  function systemTheme() {
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyTheme(theme, persist) {
    if (theme === "light") {
      root.setAttribute("data-theme", "light");
    } else {
      root.setAttribute("data-theme", "dark");
    }
    if (persist) {
      try {
        window.localStorage.setItem(STORAGE_KEY, theme);
      } catch (error) {
        /* Private mode: the choice simply does not persist. */
      }
    }
    var label = root.getAttribute("data-theme") === "dark"
      ? root.getAttribute("data-label-light")
      : root.getAttribute("data-label-dark");
    var buttons = document.querySelectorAll("[data-theme-toggle]");
    for (var i = 0; i < buttons.length; i += 1) {
      if (label) {
        buttons[i].setAttribute("aria-label", label);
        buttons[i].setAttribute("title", label);
      }
        buttons[i].hidden = false;
      buttons[i].setAttribute("aria-pressed", root.getAttribute("data-theme") === "dark" ? "true" : "false");
    }
  }

  var saved = storedTheme();
  applyTheme(saved || systemTheme(), false);

 var themeTimer = 0;

 function commitTheme(theme, persist) {
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduceMotion) {
   root.classList.remove("theme-changing");
   applyTheme(theme, persist);
   return;
  }
  root.classList.add("theme-changing");
  applyTheme(theme, persist);
  window.clearTimeout(themeTimer);
  themeTimer = window.setTimeout(function () {
   root.classList.remove("theme-changing");
  }, 320);
 }

  document.addEventListener("click", function (event) {
    var toggle = event.target.closest && event.target.closest("[data-theme-toggle]");
    if (toggle) {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      commitTheme(next, true);
      return;
    }

    var copy = event.target.closest && event.target.closest("[data-copy]");
    if (copy) {
      event.preventDefault();
      copyHash(copy);
    }
  });

  if (window.matchMedia) {
    var query = window.matchMedia("(prefers-color-scheme: dark)");
    var onSystemChange = function () {
      if (!storedTheme()) {
        commitTheme(systemTheme(), false);
      }
    };
    if (query.addEventListener) {
      query.addEventListener("change", onSystemChange);
    } else if (query.addListener) {
      query.addListener(onSystemChange);
    }
  }

  /* Language picker: compact icon, animated panel. */
var langMenus = [];
var langReduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function syncLangMenu(state, open) {
  if (state.summary) {
    state.summary.setAttribute("aria-expanded", open ? "true" : "false");
  }
}

var langNodes = document.querySelectorAll("[data-lang-menu]");
for (var l = 0; l < langNodes.length; l += 1) {
  (function (menu) {
    var summary = menu.querySelector("summary");
    var closeTimer = null;
    var state = { menu: menu, summary: summary, close: null, clear: null };

    function clearClose() {
      if (closeTimer) {
        window.clearTimeout(closeTimer);
        closeTimer = null;
      }
    }

    function finishClose() {
      menu.open = false;
      menu.classList.remove("is-closing");
      closeTimer = null;
      syncLangMenu(state, false);
    }

    function closeMenu() {
      if (!menu.open || menu.classList.contains("is-closing")) {
        return;
      }
      if (langReduceMotion) {
        finishClose();
        return;
      }
      menu.classList.add("is-closing");
      closeTimer = window.setTimeout(finishClose, 180);
    }

    function openMenu() {
      clearClose();
      menu.classList.remove("is-closing");
      for (var m = 0; m < langMenus.length; m += 1) {
        var other = langMenus[m];
        if (other.menu !== menu && other.menu.open) {
          other.clear();
          other.menu.classList.remove("is-closing");
          other.menu.open = false;
          syncLangMenu(other, false);
        }
      }
      menu.open = true;
      syncLangMenu(state, true);
    }

    state.close = closeMenu;
    state.clear = clearClose;
    langMenus.push(state);
    if (!summary) {
      return;
    }

    summary.addEventListener("click", function (event) {
      event.preventDefault();
      if (menu.classList.contains("is-closing")) {
        clearClose();
        menu.classList.remove("is-closing");
        syncLangMenu(state, true);
        return;
      }
      if (menu.open) {
        closeMenu();
      } else {
        openMenu();
      }
    });

    var current = menu.querySelector(".is-current");
    if (current) {
      current.addEventListener("click", function () {
        closeMenu();
        summary.focus();
      });
    }
  })(langNodes[l]);
}

document.addEventListener("click", function (event) {
  for (var m = 0; m < langMenus.length; m += 1) {
    var state = langMenus[m];
    if (state.menu.open && !state.menu.contains(event.target)) {
      state.close();
    }
  }
});

document.addEventListener("keydown", function (event) {
  if (event.key !== "Escape") {
    return;
  }
  for (var m = 0; m < langMenus.length; m += 1) {
    var state = langMenus[m];
    if (state.menu.open) {
      state.close();
      if (state.summary) {
        state.summary.focus();
      }
    }
  }
});

/* Copy a SHA-256 string to the clipboard, with an honest fallback. */
  function copyHash(button) {
    var target = document.getElementById(button.getAttribute("data-copy"));
    if (!target) {
      return;
    }
    var text = target.getAttribute("data-hash") || target.textContent.trim();
    var done = button.getAttribute("data-copied") || "Copied";
    var failed = button.getAttribute("data-copy-failed") || "Select and copy the text";
    var original = button.getAttribute("data-label") || button.textContent;
    var finish = function (message) {
      button.textContent = message;
      window.setTimeout(function () {
        button.textContent = original;
      }, 2600);
    };

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        finish(done);
      }, function () {
        selectText(target);
        finish(failed);
      });
      return;
    }
    selectText(target);
    finish(failed);
  }

  function selectText(node) {
    var range = document.createRange();
    range.selectNodeContents(node);
    var selection = window.getSelection();
    if (selection) {
      selection.removeAllRanges();
      selection.addRange(range);
    }
  }

  /* Mobile navigation: plain <details> works without JS; the animation is enhancement only. */
var drawer = document.querySelector("[data-nav-drawer]");
if (drawer) {
var summary = drawer.querySelector("summary");
var closeTimer = null;
var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

var openDrawer = function () {
if (closeTimer) {
window.clearTimeout(closeTimer);
closeTimer = null;
}
drawer.classList.remove("is-closing");
drawer.open = true;
};

var closeDrawer = function () {
if (!drawer.open || drawer.classList.contains("is-closing")) {
return;
}
if (reduceMotion) {
drawer.open = false;
return;
}
drawer.classList.add("is-closing");
closeTimer = window.setTimeout(function () {
drawer.open = false;
drawer.classList.remove("is-closing");
closeTimer = null;
}, 180);
};

if (summary) {
summary.addEventListener("click", function (event) {
event.preventDefault();
if (drawer.classList.contains("is-closing")) {
if (closeTimer) {
window.clearTimeout(closeTimer);
closeTimer = null;
}
drawer.classList.remove("is-closing");
return;
}
if (drawer.open) {
closeDrawer();
} else {
openDrawer();
}
});
}

document.addEventListener("click", function (event) {
if (drawer.open && !drawer.contains(event.target)) {
closeDrawer();
}
});
document.addEventListener("keydown", function (event) {
if (event.key === "Escape" && drawer.open) {
closeDrawer();
if (summary) {
summary.focus();
}
}
});
var drawerLinks = drawer.querySelectorAll("a");
for (var k = 0; k < drawerLinks.length; k += 1) {
drawerLinks[k].addEventListener("click", function () {
closeDrawer();
});
}
}

var year = document.querySelector("[data-year]");
  if (year) {
    year.textContent = String(new Date().getFullYear());
  }

  /* Mark the section the visitor is reading in the table of contents. */
  var tocLinks = document.querySelectorAll(".toc a[href^=\"#\"]");
  if (tocLinks.length && "IntersectionObserver" in window) {
    var map = {};
    var sections = [];
    for (var j = 0; j < tocLinks.length; j += 1) {
      var id = tocLinks[j].getAttribute("href").slice(1);
      var section = document.getElementById(id);
      if (section) {
        map[id] = tocLinks[j];
        sections.push(section);
      }
    }
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        var link = map[entry.target.id];
        if (!link) {
          return;
        }
        if (entry.isIntersecting) {
          link.setAttribute("aria-current", "true");
        } else {
          link.removeAttribute("aria-current");
        }
      });
    }, { rootMargin: "-20% 0px -65% 0px" });
    sections.forEach(function (section) {
      observer.observe(section);
    });
  }
}());