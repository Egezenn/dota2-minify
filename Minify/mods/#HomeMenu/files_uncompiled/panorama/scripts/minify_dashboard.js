var MinifyMenu = (function () {
  "use strict";
  // The patch hook fills these arrays before resourcecompiler runs.
  var mods = /* MINIFY_NAMES */ [];
  var releases = /* MINIFY_RELEASES */ [];
  var feed = "https://api.github.com/repos/Egezenn/dota2-minify/releases?per_page=8";
  var months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  var refreshInterval = 30 * 60 * 1000;
  var lastRequest = 0;
  var initialized = false;

  function append(type, parent, style) {
    var panel = $.CreatePanel(type, parent, "");
    panel.AddClass(style);
    return panel;
  }

  function label(parent, style, text) {
    var item = append("Label", parent, style);
    item.text = text;
  }

  function renderMods() {
    var list = $("#MinifyInstalledModList");
    $("#MinifyCount").text = mods ? String(mods.length) : "";
    if (!mods || !mods.length) {
      label(list, "MinifyEmpty", mods ? "No mods enabled." : "Mod information unavailable.");
      return;
    }
    mods.forEach(function (name) {
      var row = append("Panel", list, "MinifyMod");
      append("Panel", row, "MinifyCheck");
      label(row, "MinifyModName", name);
    });
  }

  function stableReleases(rows) {
    if (!Array.isArray(rows)) return [];
    return rows
      .filter(function (row) {
        return (
          row &&
          !row.draft &&
          !row.prerelease &&
          /^(?:Minify-)?v?\d+(?:\.\d+){0,3}$/i.test(row.tag_name) &&
          /^\d{4}-(0[1-9]|1[0-2])-\d\d/.test(row.published_at)
        );
      })
      .slice(0, 3)
      .map(function (row) {
        return {
          tag_name: row.tag_name,
          published_at: row.published_at.slice(0, 10),
          body: typeof row.body === "string" ? row.body : "",
        };
      });
  }

  // Render Markdown as plain text. Panorama treats a leading # as a localization key.
  function formatBody(parent, body) {
    var lines = [];
    function flush() {
      if (lines.length) label(parent, "MinifyNotes", lines.join("\n"));
      lines = [];
    }
    body.split(/\r?\n/).forEach(function (raw) {
      var line = raw
        .trim()
        .replace(/!\[[^\]]*\]\([^)]+\)/g, "")
        .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
        .replace(/<[^>]*>/g, "")
        .replace(/[{}\x00-\x1f\x60]/g, "")
        .replace(/\*\*/g, "")
        .trim();
      if (!line) {
        flush();
      } else if (/^#+\s/.test(line)) {
        flush();
        label(parent, "MinifySection", line.replace(/^#+\s+/, ""));
      } else {
        lines.push(line.replace(/^[-*+]\s+/, "\u2022  ").replace(/^#/, "\u200b#"));
      }
    });
    flush();
  }

  function renderFeed() {
    var list = $("#MinifyReleases");
    list.RemoveAndDeleteChildren();
    if (!releases.length) {
      label(list, "MinifyEmpty", "Open All Releases for the latest notes.");
      return;
    }
    releases.forEach(function (item) {
      var entry = append("Panel", list, "MinifyEntry");
      var header = append("Panel", entry, "MinifyEntryHeader");
      label(header, "MinifyVersion", item.tag_name.replace(/^Minify-/i, ""));
      var date = item.published_at.split("-");
      label(header, "MinifyEntryDate", Number(date[2]) + " " + months[Number(date[1]) - 1] + " " + date[0]);
      formatBody(entry, item.body || "See the full release on GitHub.");
    });
  }

  function refresh() {
    var now = Date.now();
    if (now - lastRequest < refreshInterval || typeof $.AsyncWebRequest !== "function") return;
    lastRequest = now;
    var root = $.GetContextPanel();
    try {
      $.AsyncWebRequest(feed, {
        type: "GET",
        dataType: "json",
        timeout: 8000,
        success: function (data) {
          try {
            if (!root.IsValid() || lastRequest !== now) return;
            var next = stableReleases(typeof data === "string" ? JSON.parse(data) : data);
            if (!next.length || JSON.stringify(next) === JSON.stringify(releases)) return;
            releases = next;
            renderFeed();
          } catch (ignored) {
            /* Keep the packaged entries. */
          }
        },
      });
    } catch (ignored) {
      /* Client has no HTTP support. */
    }
  }

  return function () {
    if (!initialized) {
      releases = stableReleases(releases);
      renderMods();
      renderFeed();
      initialized = true;
    }
    refresh();
  };
})();

function MinifyOpenPage() {
  $.GetContextPanel().AddClass("MinifyDashboardActive");
  $("#MinifyDashboardPage").AddClass("PageVisible");
  MinifyMenu();
}

function MinifyClosePage() {
  $("#MinifyDashboardPage").RemoveClass("PageVisible");
  $.GetContextPanel().RemoveClass("MinifyDashboardActive");
}

function MinifyBackToDashboard() {
  MinifyClosePage();
  $.DispatchEvent("Activated", $("#TopBarHome"), "mouse");
}
