// apply the saved or system colour scheme before first paint to avoid a flash
      try {
        var t = localStorage.getItem("q90-theme");
        var dark = t ? t === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
        if (dark) document.documentElement.classList.add("dark");
      } catch (e) {}
