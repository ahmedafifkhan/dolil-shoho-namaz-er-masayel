(() => {
  const body = document.body;
  const currentPage = body.dataset.current || "index.html";
  const isChapter = currentPage.startsWith("chapters/");
  const rootPrefix = isChapter ? "../" : "";
  const tocContainer = document.getElementById("table-of-contents");
  const searchInput = document.getElementById("book-search");
  const searchResults = document.getElementById("search-results");
  const searchStatus = document.getElementById("search-status");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("backdrop");
  const storage = window.localStorage;

  const normalize = (value) => value
    .normalize("NFC")
    .toLocaleLowerCase()
    .replace(/[\u064B-\u065F\u0670\u06D6-\u06ED]/g, "")
    .replace(/\u0640/g, "")
    .trim();

  const rootHref = (url) => `${rootPrefix}${url}`;

  function setTheme(theme) {
    body.dataset.theme = theme;
    const select = document.getElementById("theme-select");
    if (select) select.value = theme;
    storage.setItem("reader-theme", theme);
  }

  const savedTheme = storage.getItem("reader-theme");
  if (savedTheme && ["light", "sepia", "dark"].includes(savedTheme)) {
    setTheme(savedTheme);
  }
  document.getElementById("theme-select")?.addEventListener("change", (event) => {
    setTheme(event.target.value);
  });

  const savedFontSize = Number(storage.getItem("reader-font-size")) || 21;
  let fontSize = Math.min(30, Math.max(17, savedFontSize));
  const applyFontSize = () => {
    body.dataset.readerSize = String(fontSize);
    storage.setItem("reader-font-size", String(fontSize));
  };
  applyFontSize();
  document.getElementById("font-larger")?.addEventListener("click", () => {
    fontSize = Math.min(30, fontSize + 1);
    applyFontSize();
  });
  document.getElementById("font-smaller")?.addEventListener("click", () => {
    fontSize = Math.max(17, fontSize - 1);
    applyFontSize();
  });

  function setSidebarOpen(open) {
    if (window.matchMedia("(max-width: 800px)").matches) {
      body.classList.toggle("sidebar-open", open);
    } else {
      body.classList.toggle("sidebar-collapsed", !open);
      storage.setItem("sidebar-collapsed", String(!open));
    }
    document.getElementById("sidebar-toggle")?.setAttribute("aria-expanded", String(open));
  }

  if (window.matchMedia("(min-width: 801px)").matches && storage.getItem("sidebar-collapsed") === "true") {
    body.classList.add("sidebar-collapsed");
    document.getElementById("sidebar-toggle")?.setAttribute("aria-expanded", "false");
  }
  document.getElementById("sidebar-toggle")?.addEventListener("click", () => {
    if (window.matchMedia("(max-width: 800px)").matches) {
      setSidebarOpen(!body.classList.contains("sidebar-open"));
    } else {
      setSidebarOpen(body.classList.contains("sidebar-collapsed"));
    }
  });
  document.getElementById("sidebar-close")?.addEventListener("click", () => setSidebarOpen(false));
  backdrop?.addEventListener("click", () => setSidebarOpen(false));

  function renderToc(entries, parent, depth = 0) {
    const list = document.createElement("ul");
    entries.forEach((entry) => {
      const item = document.createElement("li");
      const cleanTarget = entry.url.split("#")[0];
      const isCurrent = cleanTarget === currentPage;
      const hasChildren = entry.children?.length > 0;
      if (hasChildren) {
        const details = document.createElement("details");
        details.open = depth === 0
          ? isCurrent
          : Boolean(location.hash && entry.url.endsWith(location.hash));
        const summary = document.createElement("summary");
        const link = document.createElement("a");
        link.href = rootHref(entry.url);
        link.textContent = entry.title;
        if (isCurrent) link.setAttribute("aria-current", "page");
        summary.append(link);
        details.append(summary);
        renderToc(entry.children, details, depth + 1);
        item.append(details);
      } else {
        const link = document.createElement("a");
        link.className = "toc-link";
        link.href = rootHref(entry.url);
        link.textContent = entry.title;
        if (isCurrent) link.setAttribute("aria-current", "page");
        item.append(link);
      }
      list.append(item);
    });
    parent.append(list);
  }

  fetch(`${rootPrefix}toc.json`)
    .then((response) => {
      if (!response.ok) throw new Error(`Could not load contents (${response.status})`);
      return response.json();
    })
    .then((entries) => {
      tocContainer.replaceChildren();
      renderToc(entries, tocContainer);
    })
    .catch(() => {
      tocContainer.textContent = "সূচিপত্র লোড করা যায়নি। পৃষ্ঠা পুনরায় লোড করুন।";
    });

  let searchIndexPromise;
  const loadSearchIndex = () => {
    if (!searchIndexPromise) {
      searchIndexPromise = fetch(`${rootPrefix}search-index.json`)
        .then((response) => {
          if (!response.ok) throw new Error(`Could not load search index (${response.status})`);
          return response.json();
        });
    }
    return searchIndexPromise;
  };

  function renderSearchResults(records, query) {
    const terms = normalize(query).split(/\s+/).filter(Boolean);
    const matches = records.filter((record) => {
      const text = normalize(`${record.title} ${record.text}`);
      return terms.every((term) => text.includes(term));
    }).slice(0, 30);

    searchResults.replaceChildren();
    searchResults.hidden = false;
    tocContainer.hidden = true;
    if (!matches.length) {
      searchStatus.textContent = "কোনো ফল পাওয়া যায়নি";
      return;
    }

    searchStatus.textContent = matches.length === 30 ? "৩০টির বেশি ফল থাকতে পারে" : `${matches.length}টি ফল`;
    const list = document.createElement("ul");
    matches.forEach((record) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.className = "search-result";
      link.href = rootHref(record.url);
      const title = document.createElement("strong");
      title.textContent = record.title;
      const snippet = document.createElement("span");
      snippet.textContent = record.text;
      link.append(title, snippet);
      item.append(link);
      list.append(item);
    });
    searchResults.append(list);
  }

  let searchTimer;
  searchInput?.addEventListener("input", () => {
    window.clearTimeout(searchTimer);
    const query = searchInput.value.trim();
    if (!query) {
      searchResults.hidden = true;
      tocContainer.hidden = false;
      searchResults.replaceChildren();
      searchStatus.textContent = "";
      return;
    }
    searchStatus.textContent = "খোঁজা হচ্ছে…";
    searchTimer = window.setTimeout(async () => {
      try {
        renderSearchResults(await loadSearchIndex(), query);
      } catch {
        searchStatus.textContent = "অনুসন্ধান লোড করা যায়নি";
      }
    }, 140);
  });

  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      searchInput?.focus();
    } else if (event.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      event.preventDefault();
      searchInput?.focus();
    } else if (event.key === "Escape") {
      if (searchInput?.value) {
        searchInput.value = "";
        searchInput.dispatchEvent(new Event("input"));
      }
      setSidebarOpen(false);
    }
  });

  const bookmarkButton = document.getElementById("bookmark-toggle");
  const bookmarkKey = currentPage;
  const currentTitle = document.querySelector(".chapter-header h1")?.textContent?.trim()
    || document.querySelector(".book-title")?.textContent?.trim()
    || document.title;
  const getBookmarks = () => JSON.parse(storage.getItem("reader-bookmarks") || "[]");

  function renderBookmarks() {
    const list = document.getElementById("bookmark-list");
    if (!list) return;
    const bookmarks = getBookmarks();
    list.replaceChildren();
    if (!bookmarks.length) {
      const empty = document.createElement("li");
      empty.className = "muted";
      empty.textContent = "এখনো কোনো বুকমার্ক নেই";
      list.append(empty);
      return;
    }
    bookmarks.forEach((bookmark) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = rootHref(bookmark.url);
      link.textContent = bookmark.title;
      item.append(link);
      list.append(item);
    });
  }

  function updateBookmarkButton() {
    const isSaved = getBookmarks().some((bookmark) => bookmark.url === bookmarkKey);
    bookmarkButton?.setAttribute("aria-pressed", String(isSaved));
    if (bookmarkButton) {
      bookmarkButton.innerHTML = isSaved ? "★ <span>সংরক্ষিত</span>" : "☆ <span>বুকমার্ক</span>";
    }
  }

  bookmarkButton?.addEventListener("click", () => {
    const bookmarks = getBookmarks();
    const existing = bookmarks.findIndex((bookmark) => bookmark.url === bookmarkKey);
    if (existing >= 0) bookmarks.splice(existing, 1);
    else bookmarks.unshift({ url: bookmarkKey, title: currentTitle });
    storage.setItem("reader-bookmarks", JSON.stringify(bookmarks));
    updateBookmarkButton();
    renderBookmarks();
  });
  updateBookmarkButton();
  renderBookmarks();

  const readStateKey = "reader-last-position";
  let lastPosition;
  try {
    lastPosition = JSON.parse(storage.getItem(readStateKey) || "null");
  } catch {
    lastPosition = null;
  }
  const homeResumeLink = document.getElementById("home-resume-link");
  if (currentPage === "index.html" && lastPosition?.url && lastPosition.url !== "index.html") {
    homeResumeLink.href = rootHref(lastPosition.url);
    homeResumeLink.hidden = false;
  }

  let saveTimer;
  function savePosition() {
    if (currentPage !== "index.html") {
      storage.setItem(readStateKey, JSON.stringify({
        url: currentPage,
        y: Math.round(window.scrollY),
      }));
    }
    const documentHeight = document.documentElement.scrollHeight - window.innerHeight;
    const progress = documentHeight > 0 ? Math.min(100, (window.scrollY / documentHeight) * 100) : 0;
    document.getElementById("reading-progress").value = progress;
  }
  window.addEventListener("scroll", () => {
    window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(savePosition, 120);
    const documentHeight = document.documentElement.scrollHeight - window.innerHeight;
    const progress = documentHeight > 0 ? Math.min(100, (window.scrollY / documentHeight) * 100) : 0;
    document.getElementById("reading-progress").value = progress;
  }, { passive: true });

  if (lastPosition?.url === currentPage && lastPosition.y > 0) {
    window.requestAnimationFrame(() => window.scrollTo(0, lastPosition.y));
  }
  window.addEventListener("pagehide", savePosition);
  window.addEventListener("resize", () => {
    if (!window.matchMedia("(max-width: 800px)").matches) body.classList.remove("sidebar-open");
  });

  sidebar?.addEventListener("click", (event) => {
    if (event.target.closest("a") && window.matchMedia("(max-width: 800px)").matches) {
      setSidebarOpen(false);
    }
  });
})();
