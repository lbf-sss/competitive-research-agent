"use strict";

// The public site reads only prebuilt, same-origin files.
window.workbenchDemo = {
  async read(path) {
    let asset;
    if (path === "/api/bootstrap") {
      asset = "data/bootstrap.json";
    } else {
      const match = /^\/api\/runs\/(baseline|no-change|pricing-update|withdrawn-announcement)$/.exec(path);
      if (!match) throw new Error("此操作仅在本地工作台可用。");
      asset = "data/" + match[1] + "/view.json";
    }
    const response = await fetch(asset);
    if (!response.ok) throw new Error("示例资料加载失败，请刷新页面后重试。");
    return response.json();
  },
  download(id, kind) {
    const name = kind === "report" ? "research-v3.md" : "changes.md";
    return "data/" + encodeURIComponent(id) + "/" + name;
  },
};
