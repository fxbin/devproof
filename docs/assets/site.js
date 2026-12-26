/**
 * [INPUT]: 导航、示例文本和各页的本地演示控件。
 * [OUTPUT]: 切换决策历史与任务快照，更新菜单与版本检索。完整版本号匹配标题。
 * [POS]: 全站共享行为。首页判断逻辑在 home.js。
 * [PROTOCOL]: Update this header on change, then check AGENTS.md
 */
const menu = document.querySelector(".hamburger");
const nav = document.querySelector("#nav");
function menuState(open) {
  nav.classList.toggle("open",open);
  menu.setAttribute("aria-expanded",String(open));
  menu.setAttribute("aria-label",open ? "关闭菜单" : "展开菜单");
}
menu.addEventListener("click",event => {
  const opening = !nav.classList.contains("open");
  menuState(opening);
  if (opening && event.detail === 0) nav.querySelector("a").focus();
});
document.addEventListener("click",e => {
  if (!menu.contains(e.target)) menuState(false);
});
document.addEventListener("keydown",e => {
  if (e.key === "Escape" && nav.classList.contains("open")) {
    menuState(false);
    menu.focus();
  }
});
document.addEventListener("focusin",e => {
  if (!nav.contains(e.target) && e.target !== menu) menuState(false);
});
let hideNotice;
function notify(text) {
  const notice = document.querySelector(".notice");
  clearTimeout(hideNotice);
  notice.textContent = text;
  notice.classList.add("visible");
  hideNotice = setTimeout(() => notice.classList.remove("visible"),2400);
}
document.querySelectorAll("[data-copy]").forEach(button => {
  button.addEventListener("click", async () => {
    const example = document.getElementById(button.dataset.copy);
    try {
      await navigator.clipboard.writeText(example.textContent.trim());
      notify("已复制，可粘贴到编程助手");
    } catch {
      example.scrollIntoView({block:"center"});
      getSelection().selectAllChildren(example);
      notify("示例已选中，请手动复制");
    }
  });
});

// --- 每页只绑定实际存在的示例 ---
const outcome = document.querySelector(".outcome");
function bindChoices(selector,change) {
  const options = document.querySelectorAll(selector);
  options.forEach((item,index) => item.addEventListener("click",() => {
    options.forEach(button => button.setAttribute("aria-pressed",String(item === button)));
    change(index);
  }));
}
const query = document.querySelector("#query");
if (query) {
  const results = [...document.querySelectorAll(".results li")];
  const empty = results.pop();
  let pending, late = false;
  function filter(text) {
    results.forEach(li => li.hidden = !li.textContent.includes(text.trim()));
    empty.hidden = results.some(li => !li.hidden);
  }
  function update() {
    clearTimeout(pending);
    filter(query.value);
    outcome.textContent = query.value.trim() ? "点击清空，观察列表是否恢复为三本书。" : "列表已恢复，三本书按原始顺序显示。";
  }
  bindChoices(".picker button",index => {
    late = index === 1;
    query.value = "算法";
    update();
  });
  query.addEventListener("input",update);
  document.querySelector("#clear").addEventListener("click",() => {
    const previous = query.value;
    query.value = "";
    update();
    if (late && previous.trim()) {
      outcome.textContent = "已清空，旧请求还在路上…";
      pending = setTimeout(() => {
        filter(previous);
        outcome.textContent = "复现成功。搜索框已空，列表却被上一次的搜索结果覆盖。";
      },750);
    }
  });
}
const remote = document.querySelector(".remote");
if (remote) {
  const states = [
    ["003","004",outcome.textContent],
    ["002","—","线上还没执行 004。先核对这条变更的语句、锁表风险和恢复方案，再做预演。"],
    ["002","004","迁移编号顺序一致。还需检查实际结构、校验和和恢复能力，不能仅凭编号放行。"]
  ];
  bindChoices(".picker button",index => {
    const [second,last,text] = states[index];
    remote.children[2].textContent = second;
    remote.children[3].textContent = last;
    remote.children[2].classList.toggle("warn",index === 0);
    remote.children[3].classList.toggle("warn",index === 1);
    outcome.textContent = text;
  });
}
if (document.querySelector(".perf")) {
  const results = [
    "基线为五次冷启动的中位数。保持设备、网络与缓存条件一致，最多尝试三轮。",
    "压缩首图后快了 0.6 秒。确认图片质量与布局没有退化，距离目标还有 0.4 秒。",
    outcome.textContent,
    "恢复冷启动后测得 2.6 秒。比基线快 0.9 秒，仍差 0.1 秒。三轮用完，停止试验。"
  ];
  bindChoices(".perf button",index => outcome.textContent = results[index]);
}
// --- 从全开方案逐项消融，所有数值均为示例 ---
const impact = document.querySelector("#impact");
if (impact) {
  const compress = document.querySelector("#compress");
  const priority = document.querySelector("#priority");
  function updateImpact() {
    if (compress.checked && priority.checked) {
      impact.textContent = "2.6 秒 · 两项都开。比两项都关的 3.5 秒快了 0.9 秒。试着关掉其中一项。";
    } else if (priority.checked) {
      impact.textContent = "3.3 秒 · 只关压缩，比全开慢了 0.7 秒。提高优先级时，压缩贡献了 0.7 秒。";
    } else if (compress.checked) {
      impact.textContent = "2.9 秒 · 只关优先级，比全开慢了 0.3 秒。开启压缩时，提高优先级贡献了 0.3 秒。";
    } else {
      impact.textContent = "3.5 秒 · 两项都关。此时只开压缩能省 0.6 秒，优先级提高后能省 0.7 秒。两项相互影响，直接相加会多算 0.1 秒。";
    }
  }
  compress.addEventListener("change",updateImpact);
  priority.addEventListener("change",updateImpact);
  updateImpact();
}
// --- 项目记忆：回看三个时点。只切换示例，不访问用户文件。 ---
const memoryDemo = document.querySelector("#memory-demo");
if (memoryDemo) {
  const [originalNote, newNote] = memoryDemo.querySelectorAll(".note-chain li");
  const freshness = memoryDemo.querySelector("#freshness");
  const explanation = memoryDemo.querySelector("#memory-outcome");
  const evidence = memoryDemo.querySelector("#memory-evidence");
  const stages = [
    [freshness.textContent, evidence.textContent, explanation.textContent],
    ["决定已变，待复核", evidence.textContent, "迟到的请求覆盖了列表。新笔记指向原决定。只读查询仍显示上次的 done，同时给出过期原因 decision。"],
    ["已重新验证", "常规与慢网络用例均通过 · 已更新进度", "修复后重跑两条测试，再用最新修订号更新 search-fix。任务进度只有一份，两次决定都可以追溯。"]
  ];
  bindChoices("#memory-demo .picker button", index => {
    const changed = index > 0;
    originalNote.classList.toggle("previous", changed);
    originalNote.querySelector("small").textContent = changed ? "已替代" : "生效中";
    newNote.hidden = !changed;
    freshness.classList.toggle("stale", index === 1);
    [freshness.textContent, evidence.textContent, explanation.textContent] = stages[index];
  });
}

// --- 交接摘要 ---
const memo = document.querySelector("#memo");
if (memo) {
  const fields = document.querySelectorAll(".handoff input");
  const lines = ["search-fix 上次修改了搜索框的清空逻辑，清空后恢复全部书目。","上次运行 python3 -m unittest discover，两项测试通过。接手时先核对当前差异。","未验证慢速网络。下一步让旧搜索请求在清空后才返回，检查结果是否被覆盖。"];
  function refreshMemo() {
    memo.textContent = lines.filter((_,i) => fields[i].checked).join("") || "尚未提供改动范围、测试结果或未验证项。请先核对任务记录。";
  }
  fields.forEach(field => field.addEventListener("change",refreshMemo));
  refreshMemo();
}

// --- 本地版本索引 ---
const finder = document.querySelector("#find");
if (finder) {
  const groups = document.querySelectorAll(".log details");
  function filterVersions() {
    const keyword = finder.value.trim().toLowerCase();
    const exactVersion = /^v\d+\.\d+\.\d+$/.test(keyword);
    let total = 0;
    for (const group of groups) {
      let matches = 0;
      group.querySelectorAll("li").forEach(row => {
        // 完整版本号只匹配条目标题。
        row.hidden = exactVersion
          ? row.querySelector("b").textContent.toLowerCase() !== keyword
          : !row.textContent.toLowerCase().includes(keyword);
        if (!row.hidden) matches++;
      });
      group.hidden = !matches;
      group.open = Boolean(keyword && matches);
      group.querySelector("summary small").textContent = matches + " 条";
      total += matches;
    }
    document.querySelector("#count").textContent = keyword ? (total ? "找到 " + total + " 条记录" : "没有匹配结果，试试“迁移”或“v4.83”。") : "";
  }
  finder.addEventListener("input",filterVersions);
  function openGroup(id) {
    if (!/^#log-[2-8]$/.test(id)) return;
    finder.value = "";
    filterVersions();
    const group = document.querySelector(id);
    group.open = true;
    group.scrollIntoView({block:"start"});
  }
  document.querySelectorAll("[data-jump]").forEach(link => link.addEventListener("click",event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (location.hash !== link.hash) history.pushState(null,"",link.hash);
    openGroup(link.hash);
  }));
  window.addEventListener("hashchange",event => openGroup(new URL(event.newURL).hash));
  openGroup(location.hash);
}
