/**
 * [INPUT]: 场景按钮、三层图注和本页示例。
 * [OUTPUT]: 按六种场景展示缺失证据。任务续接链接到项目记忆页。
 * [POS]: 只演算本地示例，不读取仓库或执行发布。
 * [PROTOCOL]: Update this header on change, then check AGENTS.md
 */
const scenes = [
  {
    question: "清空搜索框后，列表真的恢复了吗？",
    checks: [
      ["旧版能复现列表没有恢复", "先复现故障", "用固定的书目搜索一个书名，再清空输入。把旧版保留筛选结果的行为记录下来。"],
      ["新版恢复了全部条目和原始顺序", "核对完整列表", "检查过滤结果、空白输入、重复项和条目顺序。只看列表是否非空还不够。"],
      ["旧请求迟到也不会覆盖新结果", "再测一次慢网络", "让上一次搜索请求在清空之后才返回。如果它覆盖了完整列表，就需要检查响应顺序。"]
    ],
    done:["回归检查通过", "三个场景均已覆盖。保留能让旧版本失败的测试，在下一次改动时重跑。"],
    link:"architecture",title:"使用场景"
  },
  {
    question: "上次标为已完成，现在还能沿用结论吗？",
    checks: [
      ["找到了 search-fix 的任务记录", "先确认是哪项任务", "按任务名读取当前工作树的进度。最近更新的任务可能属于另一个问题。"],
      ["已核对生效决定和当前改动", "进度可能已经过期", "上次测试后，搜索逻辑又改过。对照主工作树的决定、分支、提交和本地差异，找出受影响的路径。"],
      ["在当前代码上重跑了慢网络测试", "复查迟到的旧请求", "上次通过只说明当时的结果。让旧请求在清空之后返回，确认当前代码仍能保留完整列表。"]
    ],
    initial:[true,false,false],
    done:["可以接续这项任务", "任务、决定和当前代码已经核对，慢网络测试也通过了。结论仅覆盖这次复查的路径。"],
    link:"agents",title:"项目记忆",
    prompt:"只读接续 search-fix。对照主工作树的生效决定和本地改动，复核上次的完成记录。重跑不写项目文件的相关测试，说明未验证项。不要更新进度。"
  },
  {
    question: "把登录按钮圆角从 8px 改成 12px。",
    checks: [
      ["只修改了目标按钮的样式", "先缩小改动范围", "找出实际控制圆角的样式。确认它是否被其他页面的按钮共用。"],
      ["浏览器计算值为 12px", "确认实际效果", "检查计算样式，排除其他选择器和交互状态覆盖新值的情况。"],
      ["相邻按钮保持原样", "看一眼相邻组件", "只需检查相邻按钮及登录按钮的不同状态。这个改动无需额外的发布流程。"]
    ],
    initial:[true,true,true],
    done:["日常检查就够了", "范围和显示效果已经确认。可以直接交付这次样式修改，无需创建工作单或进度文件。"],
    link:"architecture",title:"使用场景", plain:true,
    prompt:"只把登录按钮的圆角改为 12px。检查浏览器计算值，并确认相邻按钮的样式没有变化。"
  },
  {
    question: "新版本已部署，能确认发布成功吗？",
    checks: [
      ["本地测试和构建通过", "先查代码验证", "检查受影响路径的测试和构建记录。线上有响应，也不能证明这次改动通过了回归测试。"],
      ["目标环境已运行预期版本", "确认生效版本", "核对目标环境、资源和实际运行的提交。请求成功可能来自旧版本。"],
      ["线上请求返回预期结果", "还缺线上验证", "测试已通过，新版本也已生效。再用一次获准的线上请求，核对用户实际看到的结果。"]
    ],
    done: ["这条路径已验证", "在这个示例里，代码、部署和实际行为都有证据。结论仅覆盖已测路径，不代表所有功能都已验证。"],
    link: "engineering", title: "发布与迁移",
    prompt:"请只读核对本次发布的测试结果、实际部署版本和线上行为。区分已经验证和仍未确认的部分，指出下一步该查什么。不要修改生产环境。"
  },
  {
    question: "迁移编号都到 004，可以继续吗？",
    checks: [
      ["账号、环境和数据库均已核对", "先确认目标", "从提供方只读查询资源标识。连接到了错误的数据库，后续比较就没有意义。"],
      ["本地与远端历史逐项一致", "暂缓迁移", "两边末尾都是 004，但本地有 002，远端却有 003。先确认差异来源和实际表结构。"],
      ["已验证备份恢复与旧版兼容性", "还缺恢复方案", "回滚应用代码无法恢复被删除的数据。检查备份能否还原，并用旧客户端读取新结构。"]
    ],
    initial: [true,false,true],
    done: ["可以进入预演", "已核对示例中的三项前提。下一步查看预演将修改哪些对象。实际写入仍需单独授权。"],
    link:"engineering",title:"迁移核对",
    prompt:"只读对照本地和生产数据库的迁移顺序、实际结构与恢复方案，解释有差异时应当停在哪一步。不要执行迁移。"
  },
  {
    question: "首页 LCP 从 3.5 秒降到 2.2 秒，达标了吗？",
    checks: [
      ["设备、网络和缓存条件相同", "数据不可比", "如果基线是冷启动，新结果却命中缓存，两者相减不能证明优化有效。请按同一条件重测。"],
      ["各测五次，使用稳定的中位数", "补齐测量样本", "单次最快的记录不代表稳定结果。保留原始样本，按约定的统计方式重算。"],
      ["页面功能与图片质量没有退化", "还要检查体验", "首屏内容缺失也可能让指标看起来更快。确认首图、布局和主要操作仍然正常。"]
    ],
    initial: [false,true,true],
    done: ["示例达到目标", "在同等条件下快了 1.3 秒，比 2.5 秒的目标低 0.3 秒。保留样本，停止本轮优化。"],
    link:"matrix",title:"性能优化",
    prompt:"对照首页 LCP 的基线和新样本，先判断环境能否比较，再检查功能回归。请说明能否确认达到 2.5 秒目标。"
  }
];

const tabs = document.querySelectorAll("[data-scene]");
const choices = document.querySelector("#choices");
const request = document.querySelector("#request");
const original = request.textContent;
let active = 0;

function report() {
  const scene = scenes[active];
  const flags = Array.from(choices.querySelectorAll("input"), field => field.checked);
  const missing = flags.indexOf(false);
  const [title, reason] = missing < 0 ? scene.done : scene.checks[missing].slice(1);
  document.querySelector("#counter").textContent = "0" + flags.filter(Boolean).length + " / 03";
  document.querySelectorAll(".segments b").forEach((el,i) => el.classList.toggle("on",flags[i]));
  document.querySelector(".report").classList.toggle("complete",missing < 0);
  document.querySelector("#verdict").textContent = title;
  document.querySelector("#reason").textContent = reason;
  document.querySelectorAll(".pin").forEach((pin,i) => {
    pin.classList.toggle("confirmed",active === 0 && flags[i]);
  });
}

function selectScene(index) {
  active = index;
  const scene = scenes[index];
  tabs.forEach((tab,i) => tab.setAttribute("aria-pressed", String(i === index)));
  document.querySelector("#question").textContent = scene.question;
  document.querySelector(".report a").href = scene.link + ".html";
  document.querySelector(".report a span").textContent = "查看" + scene.title;
  request.textContent = index === 0 ? original : (scene.plain ? "" : "$devproof ") + scene.prompt;
  document.querySelector("#sample").nextElementSibling.textContent = scene.plain ?
    "这项小改动可以直接交给编程助手。" : "安装 DevProof 后，复制示例并替换为你的项目情况。";
  choices.replaceChildren();
  scene.checks.forEach(([text],i) => {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = (scene.initial || [true,true,false])[i];
    label.append(input,text);
    choices.append(label);
  });
  document.querySelector(".figure").classList.remove("changed");
  report();
}

tabs.forEach((tab,i) => tab.addEventListener("click", () => selectScene(i)));
choices.addEventListener("change",() => {
  document.querySelector(".figure").classList.toggle("changed",active === 0);
  report();
});
document.querySelector(".reset").addEventListener("click", () => selectScene(active));
document.querySelectorAll(".pin").forEach((link,i) => {
  link.addEventListener("click",() => {
    selectScene(0);
    const fields = choices.querySelectorAll("input");
    fields.forEach((field,j) => field.checked = j !== i);
    report();
    document.querySelector(".figure").classList.add("changed");
    fields[i].focus({preventScroll:true});
    fields[i].parentElement.classList.add("flash");
    setTimeout(() => fields[i].parentElement.classList.remove("flash"),1800);
  });
});
selectScene(0);
