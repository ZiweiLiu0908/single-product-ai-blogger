import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Bot,
  CheckCircle2,
  Database,
  FileText,
  ImagePlus,
  Loader2,
  PlayCircle,
  RefreshCcw,
  Save,
  Settings,
  Sparkles,
  Trash2,
  Upload,
  UserRound,
} from "lucide-react";
import "./styles.css";

const API_BASE = "/api";

const STEPS = [
  { key: "step1", label: "Step 1", title: "视频样例", icon: Upload },
  { key: "step2", label: "Step 2", title: "单视频分类", icon: PlayCircle },
  { key: "step3", label: "Step 3", title: "人设总结", icon: FileText },
  { key: "step4", label: "Step 4", title: "人脸 Remix", icon: Sparkles },
  { key: "step5", label: "Step 5", title: "头像生成", icon: Bot },
  { key: "step6", label: "Step 6", title: "名称人设", icon: UserRound },
];

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  const text = await response.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text || "请求失败" };
  }
  if (!response.ok) throw new Error(data.detail || data.message || "请求失败");
  return data;
}

function allVideos(task) {
  return task?.items?.flatMap((item) => item.videos.map((video) => ({ ...video, product_id: item.product_id }))) || [];
}

function lines(value) {
  return value.split("\n").map((line) => line.trim()).filter(Boolean);
}

function extractUrls(value) {
  return Array.from(new Set((JSON.stringify(value || "").match(/(?:https?:\/\/|\/(?:uploads|generated)\/)[^\s"'<>]+/g) || []).map((url) => url.replace(/[),\]]$/, ""))));
}

function extractSummaryImages(summary) {
  if (!summary) return [];
  if (typeof summary === "string") return extractUrls(summary);
  const direct = summary["5个表现好的视频截图名称"] || summary["5个表现好的视频截图名称："] || summary["5个表现好的视频截图名称:"];
  if (Array.isArray(direct)) return direct;
  return extractUrls(summary);
}

function firstUrl(...values) {
  return values.flatMap((value) => extractUrls(value)).find(Boolean) || "";
}

function candidateImageUrl(candidate) {
  return firstUrl(candidate?.candidate_image_url, candidate?.generated_image_urls, candidate?.result, candidate?.reference_image_urls);
}

function avatarImageUrl(task) {
  return firstUrl(task?.avatar_image_url, task?.avatar_generated_image_urls, task?.avatar_result, task?.selected_remix?.selected_image);
}

function playableVideoUrl(video) {
  const url = video?.video_file || "";
  if (!url) return "";
  if (url.startsWith("/uploads/")) return url;
  return /\.(mp4|mov|webm)(\?|$)/i.test(url) ? url : "";
}

function profileName(profile) {
  return typeof profile === "object" && profile ? profile["博主名称"] || "" : "";
}

function profileSignature(profile) {
  return typeof profile === "object" && profile ? profile["博主签名"] || "" : "";
}

function JsonBlock({ value }) {
  if (value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0)) {
    return <div className="empty">暂无结果</div>;
  }
  const content = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  return <pre className="json-block">{content}</pre>;
}

function frameUrl(frame) {
  return typeof frame === "string" ? frame : frame?.url || frame?.path || "";
}

function shortText(value, limit = 360) {
  const text = value === null || value === undefined ? "" : typeof value === "object" ? JSON.stringify(value, null, 2) : String(value);
  return text.length > limit ? `${text.slice(0, limit)}...` : text;
}

function summaryFeature(summary) {
  if (!summary) return "";
  if (typeof summary === "string") return summary;
  return summary["高表现视频人设人脸特征"] || summary["高表现视频人设人脸特征："] || summary["高表现视频人设人脸特征:"] || "";
}

function summaryFeatureValue(summary, key) {
  if (!summary || typeof summary === "string") return "";
  return summary[key] || summary[`${key}：`] || summary[`${key}:`] || "";
}

function bodyDimensionText(value) {
  if (!value || typeof value !== "object") return "";
  return [value.label, value.description].filter(Boolean).join(" · ");
}

function BodyFeaturePanel({ body }) {
  if (!body || typeof body !== "object") {
    return <TextPanel title="身材特征" text={body || "暂无身材特征"} />;
  }
  const lines = [
    bodyDimensionText(body.body_frame) && `body_frame：${bodyDimensionText(body.body_frame)}`,
    bodyDimensionText(body.body_build) && `body_build：${bodyDimensionText(body.body_build)}`,
    body.body_summary && `summary：${body.body_summary}`,
  ].filter(Boolean);
  return <TextPanel title="身材特征" text={lines.join("\n") || "暂无身材特征"} />;
}

function SummaryFeaturePanels({ summary, includeFace = true }) {
  const persona = summaryFeatureValue(summary, "人设特征") || summaryFeature(summary);
  const face = summaryFeatureValue(summary, "人脸特征") || summaryFeature(summary);
  const body = summaryFeatureValue(summary, "身材特征");
  return (
    <div className="summary-feature-grid">
      <TextPanel title="人设特征" text={persona || "暂无人设特征"} />
      {includeFace && <TextPanel title="人脸特征" text={face || "暂无人脸特征"} />}
      <BodyFeaturePanel body={body} />
    </div>
  );
}

function classificationLabels(classification) {
  if (!classification || typeof classification !== "object") return [];
  return Object.entries(classification)
    .flatMap(([key, value]) => {
      if (!value || typeof value !== "object") return [];
      if (Array.isArray(value.labels)) return value.labels.map((label) => ({ key, label }));
      return value.label ? [{ key, label: value.label }] : [];
    })
    .filter((item) => item.label);
}

function profileLabels(profile) {
  const tags = profile?.["人设标签"] || {};
  return classificationLabels(tags);
}

function ImageThumb({ url, label }) {
  if (!url) return <div className="image-empty">暂无图片</div>;
  return (
    <a className="image-tile" href={url} target="_blank" rel="noreferrer">
      <img src={url} alt={label || "preview"} />
      {label && <span>{label}</span>}
    </a>
  );
}

function ImageGallery({ urls, empty = "暂无图片", limit = 20 }) {
  const list = (urls || []).filter(Boolean).slice(0, limit);
  if (!list.length) return <div className="image-empty">{empty}</div>;
  return (
    <div className="image-grid">
      {list.map((url, index) => <ImageThumb key={`${url}-${index}`} url={url} label={`Image ${index + 1}`} />)}
    </div>
  );
}

function TagList({ items, limit = 24 }) {
  const tags = (items || []).filter(Boolean).slice(0, limit);
  if (!tags.length) return <div className="empty compact">暂无标签</div>;
  return (
    <div className="tag-list">
      {tags.map((item, index) => (
        <span className="data-tag" key={`${item.key || item}-${item.label || item}-${index}`}>
          {item.label || item}
        </span>
      ))}
    </div>
  );
}

function useTaskState() {
  const [tasks, setTasks] = useState([]);
  const [task, setTask] = useState(null);

  const loadTasks = async () => {
    const data = await request("/tasks");
    setTasks(data.tasks);
    setTask((current) => {
      if (!data.tasks.length) return null;
      return data.tasks.find((item) => item.id === current?.id) || data.tasks[0];
    });
  };

  const refreshTask = async (taskId = task?.id) => {
    if (!taskId) return;
    const data = await request(`/tasks/${taskId}`);
    setTask(data.task);
    const list = await request("/tasks");
    setTasks(list.tasks);
  };

  useEffect(() => {
    loadTasks().catch(() => {});
  }, []);

  return { tasks, task, setTask, loadTasks, refreshTask };
}

function App() {
  const [view, setView] = useState("tasks");
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">AI</div>
          <div>
            <strong>单品带货</strong>
            <span>品牌号创建</span>
          </div>
        </div>
        <button className={view === "tasks" ? "nav active" : "nav"} onClick={() => setView("tasks")}>
          <Bot size={18} /> 任务工作台
        </button>
        <div className="sidebar-section">流程 Step</div>
        {STEPS.map((step) => {
          const Icon = step.icon;
          return (
            <button key={step.key} className={view === step.key ? "nav active" : "nav"} onClick={() => setView(step.key)}>
              <Icon size={18} /> {step.label} · {step.title}
            </button>
          );
        })}
        <button className={view === "prompts" ? "nav active" : "nav"} onClick={() => setView("prompts")}>
          <Settings size={18} /> Prompt 配置
        </button>
      </aside>
      <main className="main">
        {view === "tasks" && <TaskWorkspace />}
        {STEPS.map((step) => view === step.key && <StepPage key={step.key} step={step} />)}
        {view === "prompts" && <PromptSettings />}
      </main>
    </div>
  );
}

function TaskWorkspace() {
  const { tasks, task, setTask, loadTasks, refreshTask } = useTaskState();
  const [creatorCount, setCreatorCount] = useState(1);
  const [brandLink, setBrandLink] = useState("");
  const [productFiles, setProductFiles] = useState([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const totalVideos = allVideos(task).length;

  const createTask = async (event) => {
    event.preventDefault();
    setBusy("create");
    setError("");
    try {
      const form = new FormData();
      form.append("creator_count", String(creatorCount));
      if (brandLink.trim()) form.append("brand_link", brandLink.trim());
      for (const file of productFiles) form.append("product_images", file);
      const data = await request("/tasks", { method: "POST", body: form });
      setTask(data.task);
      setProductFiles([]);
      await loadTasks();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  };

  const deleteTask = async () => {
    if (!task) return;
    setBusy("delete");
    setError("");
    try {
      await request(`/tasks/${task.id}`, { method: "DELETE" });
      setTask(null);
      await loadTasks();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="workspace">
      <header className="page-header">
        <div>
          <h1>单品带货品牌号创建模块</h1>
          <p>创建任务后，从左侧 Step 1 开始逐步运行。</p>
        </div>
        <button className="ghost" onClick={() => refreshTask()}>
          <RefreshCcw size={16} /> 刷新
        </button>
      </header>
      {error && <div className="alert">{error}</div>}

      <section className="panel">
        <div className="panel-title">
          <h2>创建任务</h2>
          <span>输入 10 张单品图或品牌 link</span>
        </div>
        <form className="create-form" onSubmit={createTask}>
          <label>
            AI 博主个数 N
            <input type="number" min="1" value={creatorCount} onChange={(e) => setCreatorCount(Number(e.target.value))} />
          </label>
          <label>
            品牌 link
            <input value={brandLink} onChange={(e) => setBrandLink(e.target.value)} placeholder="可选：自动抓取页面图片" />
          </label>
          <label>
            单品图
            <input type="file" accept="image/*" multiple onChange={(e) => setProductFiles(Array.from(e.target.files || []))} />
          </label>
          <button className="primary" disabled={busy === "create"}>
            {busy === "create" ? <Loader2 className="spin" size={16} /> : <ImagePlus size={16} />} 创建
          </button>
        </form>
      </section>

      <div className="content-grid">
        <TaskList tasks={tasks} task={task} setTask={setTask} />
        <section className="panel flow-panel">
          {!task ? (
            <div className="empty large">先创建或选择一个任务</div>
          ) : (
            <>
              <div className="task-head">
                <div>
                  <h2>{task.id}</h2>
                  <p>N={task.creator_count}，商品 {task.items.length} 个，视频 {totalVideos} 条</p>
                </div>
                <button className="danger" onClick={deleteTask} disabled={busy === "delete"}>
                  <Trash2 size={16} /> 删除
                </button>
              </div>
              <StepOverview task={task} />
            </>
          )}
        </section>
      </div>
    </div>
  );
}

function StepPage({ step }) {
  const { tasks, task, setTask, refreshTask } = useTaskState();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [refs, setRefs] = useState("");
  const [candidateImages, setCandidateImages] = useState("");
  const [selectedImage, setSelectedImage] = useState("");

  useEffect(() => {
    if (task?.summary_result && !refs) setRefs(extractSummaryImages(task.summary_result).join("\n"));
    if (task?.remix_candidates?.length && !candidateImages) setCandidateImages(extractUrls(task.remix_candidates).join("\n"));
  }, [task?.id, task?.summary_result, task?.remix_candidates]);

  const runRequest = async (label, path, body) => {
    if (!task) return;
    setBusy(label);
    setError("");
    const timer = setInterval(() => refreshTask(task.id).catch(() => {}), 1500);
    try {
      const data = await request(path, {
        method: "POST",
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      setTask(data.task);
      await refreshTask(task.id);
    } catch (err) {
      setError(err.message);
      await refreshTask(task.id).catch(() => {});
    } finally {
      clearInterval(timer);
      setBusy("");
    }
  };

  return (
    <div className="workspace">
      <header className="page-header">
        <div>
          <h1>{step.label}：{step.title}</h1>
          <p>{task ? task.id : "请选择任务"}</p>
        </div>
        <button className="ghost" onClick={() => { setError(""); refreshTask(); }}>
          <RefreshCcw size={16} /> 刷新
        </button>
      </header>
      {error && <div className="alert">{error}</div>}

      <div className="content-grid">
        <TaskList tasks={tasks} task={task} setTask={setTask} />
        <section className="panel flow-panel">
          {!task ? (
            <div className="empty large">先选择一个任务</div>
          ) : (
            <>
              <StepStatus task={task} stepKey={step.key} />
              <StepActions
                stepKey={step.key}
                task={task}
                busy={busy}
                refs={refs}
                setRefs={setRefs}
                candidateImages={candidateImages}
                setCandidateImages={setCandidateImages}
                selectedImage={selectedImage}
                setSelectedImage={setSelectedImage}
                runRequest={runRequest}
              />
              <StepReadablePanels stepKey={step.key} task={task} refs={refs} candidateImages={candidateImages} selectedImage={selectedImage} />
              <details className="debug-details">
                <summary>调试 JSON 输入 / 输出</summary>
                <div className="io-grid">
                  <section className="result-card">
                    <h3>输入 JSON</h3>
                    <JsonBlock value={buildStepInput(step.key, task, refs, candidateImages, selectedImage)} />
                  </section>
                  <section className="result-card">
                    <h3>输出 JSON</h3>
                    <JsonBlock value={buildStepOutput(step.key, task)} />
                  </section>
                </div>
              </details>
              {step.key === "step1" && <ProductRows task={task} refreshTask={refreshTask} setError={setError} />}
            </>
          )}
        </section>
      </div>
    </div>
  );
}

function StepReadablePanels({ stepKey, task, refs, candidateImages, selectedImage }) {
  return (
    <div className="readable-grid">
      <section className="readable-card">
        <div className="section-title">
          <h3>输入内容</h3>
          <span>{readableInputHint(stepKey)}</span>
        </div>
        <ReadableInput stepKey={stepKey} task={task} refs={refs} candidateImages={candidateImages} selectedImage={selectedImage} />
      </section>
      <section className="readable-card">
        <div className="section-title">
          <h3>输出内容</h3>
          <span>{readableOutputHint(stepKey)}</span>
        </div>
        <ReadableOutput stepKey={stepKey} task={task} selectedImage={selectedImage} />
      </section>
    </div>
  );
}

function readableInputHint(stepKey) {
  return {
    step1: "商品图与参数",
    step2: "视频与抽帧",
    step3: "分类结果与图片",
    step4: "5 张参考人脸",
    step5: "最终四拼图",
    step6: "头像与人设总结",
  }[stepKey];
}

function readableOutputHint(stepKey) {
  return {
    step1: "商品对应视频",
    step2: "单视频人设分类",
    step3: "总结与候选截图",
    step4: "5 张四拼图与最终选择",
    step5: "生成头像",
    step6: "名称、签名、人设标签",
  }[stepKey];
}

function ReadableInput({ stepKey, task, refs, candidateImages, selectedImage }) {
  const videos = allVideos(task);
  if (stepKey === "step1") {
    return (
      <div className="readable-stack">
        <div className="metric-row">
          <div><strong>{task.creator_count}</strong><span>AI 博主个数 N</span></div>
          <div><strong>{task.items.length}</strong><span>商品图</span></div>
          <div><strong>{task.search_video_count_per_product}</strong><span>每商品目标视频</span></div>
        </div>
        <ImageGallery urls={task.items.map((item) => item.product_image)} empty="暂无商品图" limit={30} />
      </div>
    );
  }
  if (stepKey === "step2") {
    return <VideoReadableList videos={videos} showFrames />;
  }
  if (stepKey === "step3") {
    return <VideoReadableList videos={videos} showFrames showClassification />;
  }
  if (stepKey === "step4") {
    const referenceUrls = lines(refs).length ? lines(refs) : extractSummaryImages(task.summary_result);
    return (
      <div className="readable-stack">
        <SummaryFeaturePanels summary={task.summary_result} />
        <ImageGallery urls={referenceUrls} empty="暂无参考人脸图" limit={5} />
      </div>
    );
  }
  if (stepKey === "step5") {
    const selected = firstUrl(selectedImage, task.selected_remix?.selected_image);
    return (
      <div className="readable-stack">
        <TextPanel title="选择原因" text={task.selected_remix?.reason || "暂无选择原因"} />
        <ImageGallery urls={[selected]} empty="暂无最终四拼图" limit={1} />
      </div>
    );
  }
  const avatar = avatarImageUrl(task);
  const selected = firstUrl(selectedImage, task.selected_remix?.selected_image);
  return (
    <div className="readable-stack">
      <div className="paired-preview">
        <div>
          <strong>最终头像</strong>
          <ImageGallery urls={[avatar]} empty="暂无头像" limit={1} />
        </div>
        <div>
          <strong>最终四拼图</strong>
          <ImageGallery urls={[selected]} empty="暂无四拼图" limit={1} />
        </div>
      </div>
      <SummaryFeaturePanels summary={task.summary_result} />
    </div>
  );
}

function ReadableOutput({ stepKey, task }) {
  const videos = allVideos(task);
  if (stepKey === "step1") {
    return <ProductVideoOutput task={task} />;
  }
  if (stepKey === "step2") {
    return <ClassificationOutput videos={videos} />;
  }
  if (stepKey === "step3") {
    return (
      <div className="readable-stack">
        <SummaryFeaturePanels summary={task.summary_result} />
        <ImageGallery urls={extractSummaryImages(task.summary_result)} empty="暂无候选截图" limit={5} />
      </div>
    );
  }
  if (stepKey === "step4") {
    const candidates = task.remix_candidates || [];
    const selected = firstUrl(task.selected_remix?.selected_image);
    return (
      <div className="readable-stack">
        <div className="image-grid">
          {candidates.map((candidate) => (
            <ImageThumb key={candidate.candidate_id} url={candidateImageUrl(candidate)} label={`Candidate ${candidate.index}`} />
          ))}
        </div>
        <div className="selected-preview readable-selected">
          <div>
            <strong>AI 选中的最终四拼图</strong>
            <p>{task.selected_remix?.reason || "暂无选择结果"}</p>
          </div>
          {selected ? <img src={selected} alt="selected remix" /> : <div className="image-empty">未选择</div>}
        </div>
      </div>
    );
  }
  if (stepKey === "step5") {
    const avatar = avatarImageUrl(task);
    return (
      <div className="readable-stack">
        <ImageGallery urls={[avatar]} empty="暂无头像" limit={1} />
        <TextPanel title="生成结果" text={task.avatar_result?.result || "暂无结果"} />
      </div>
    );
  }
  const profile = task.profile_result || {};
  return (
    <div className="profile-readable">
      <div className="profile-hero">
        {avatarImageUrl(task) ? <img src={avatarImageUrl(task)} alt="final avatar" /> : <div className="image-empty">暂无头像</div>}
        <div>
          <strong>{profileName(profile) || "未生成名称"}</strong>
          <p>{profileSignature(profile) || "未生成签名"}</p>
        </div>
      </div>
      <TagList items={profileLabels(profile)} />
    </div>
  );
}

function TextPanel({ title, text }) {
  return (
    <div className="text-panel">
      <strong>{title}</strong>
      <p>{shortText(text || "暂无内容", 900)}</p>
    </div>
  );
}

function VideoReadableList({ videos, showFrames = false, showClassification = false }) {
  if (!videos.length) return <div className="empty compact">暂无视频</div>;
  return (
    <div className="readable-video-list">
      {videos.slice(0, 12).map((video) => (
        <div className="readable-video" key={video.video_id}>
          <div className="video-card-head">
            <a href={video.source_url || video.video_file} target="_blank" rel="noreferrer">
              {video.source_blogger?.name || video.video_id}
            </a>
            <span>view {video.view || 0}</span>
          </div>
          {showFrames && (
            <div className="frame-strip large">
              {(video.frames || []).slice(0, 5).map((frame, index) => (
                <a key={`${video.video_id}-${index}`} href={frameUrl(frame)} target="_blank" rel="noreferrer">
                  <img src={frameUrl(frame)} alt={`${video.video_id}-${index}`} />
                </a>
              ))}
            </div>
          )}
          {showClassification && <TagList items={classificationLabels(video.classification_result)} limit={10} />}
        </div>
      ))}
    </div>
  );
}

function ProductVideoOutput({ task }) {
  if (!allVideos(task).length) return <div className="empty compact">暂无视频</div>;
  return (
    <div className="product-output-list">
      {task.items.map((item) => (
        <div className="product-output" key={item.product_id}>
          <img src={item.product_image} alt={item.product_id} />
          <div>
            <strong>{item.product_id}</strong>
            <span>{item.videos.length} 条视频 · {item.is_search_completed ? "已完成" : "未完成"}</span>
            <VideoReadableList videos={item.videos.map((video) => ({ ...video, product_id: item.product_id }))} showFrames />
          </div>
        </div>
      ))}
    </div>
  );
}

function ClassificationOutput({ videos }) {
  const classified = videos.filter((video) => video.classification_result);
  if (!classified.length) return <div className="empty compact">暂无分类结果</div>;
  return (
    <div className="classification-grid">
      {classified.slice(0, 24).map((video) => (
        <div className="classification-card" key={video.video_id}>
          <strong>{video.source_blogger?.name || video.video_id}</strong>
          <span>view {video.view || 0}</span>
          <TagList items={classificationLabels(video.classification_result)} limit={10} />
        </div>
      ))}
    </div>
  );
}

function StepVisuals({ stepKey, task, candidateImages, selectedImage }) {
  if (stepKey === "step4") {
    const candidates = task.remix_candidates || [];
    const selected = firstUrl(task.selected_remix?.selected_image, selectedImage);
    return (
      <section className="visual-section">
        <div className="section-title">
          <h3>Nano 生成四拼图候选</h3>
          <span>{candidates.length}/5 张</span>
        </div>
        <div className="image-grid">
          {candidates.map((candidate) => {
            const imageUrl = candidateImageUrl(candidate);
            return (
              <a className="image-tile" key={candidate.candidate_id} href={imageUrl || undefined} target="_blank" rel="noreferrer">
                {imageUrl ? <img src={imageUrl} alt={`remix-${candidate.index}`} /> : <div className="image-empty">无图片</div>}
                <span>Candidate {candidate.index}</span>
              </a>
            );
          })}
        </div>
        <div className="selected-preview">
          <div>
            <strong>AI 选中的最终四拼图</strong>
            <p>{task.selected_remix?.reason || "等待点击 AI 选择最终四拼图"}</p>
          </div>
          {selected && <img src={selected} alt="selected remix" />}
        </div>
      </section>
    );
  }

  if (stepKey === "step5") {
    const avatar = avatarImageUrl(task);
    return (
      <section className="visual-section">
        <div className="section-title">
          <h3>头像预览</h3>
          <span>{task.avatar_image_url ? "已生成" : "等待生成"}</span>
        </div>
        <div className="avatar-preview">
          {avatar ? <img src={avatar} alt="avatar preview" /> : <div className="image-empty">暂无头像</div>}
          <div>
            <strong>最终头像</strong>
            <p>{task.avatar_result?.result || "暂无结果"}</p>
          </div>
        </div>
      </section>
    );
  }

  if (stepKey === "step6") {
    const avatar = avatarImageUrl(task);
    const name = profileName(task.profile_result);
    const signature = profileSignature(task.profile_result);
    return (
      <section className="visual-section">
        <div className="section-title">
          <h3>最终 AI 博主</h3>
          <span>{task.profile_name_signature_english ? "英文名称/签名" : "待生成"}</span>
        </div>
        <div className="profile-preview">
          {avatar ? <img src={avatar} alt="final avatar" /> : <div className="image-empty">暂无头像</div>}
          <div>
            <strong>{name || "未生成名称"}</strong>
            <p>{signature || "未生成签名"}</p>
          </div>
        </div>
      </section>
    );
  }

  return null;
}

function TaskList({ tasks, task, setTask }) {
  return (
    <section className="panel task-list">
      <div className="panel-title">
        <h2>任务列表</h2>
        <span>{tasks.length} 个任务</span>
      </div>
      {tasks.map((item) => (
        <button key={item.id} className={task?.id === item.id ? "task-row active" : "task-row"} onClick={() => setTask(item)}>
          <strong>{item.id}</strong>
          <span>{item.items.length} 个商品 / {allVideos(item).length} 条视频</span>
        </button>
      ))}
    </section>
  );
}

function StepOverview({ task }) {
  return (
    <div className="step-overview">
      {STEPS.map((step) => (
        <div className="status-card" key={step.key}>
          <strong>{step.label} · {step.title}</strong>
          <StepProgress state={task.workflow?.[step.key] || deriveStepState(task, step.key)} />
        </div>
      ))}
    </div>
  );
}

function StepStatus({ task, stepKey }) {
  return (
    <section className="status-panel">
      <StepProgress state={task.workflow?.[stepKey] || deriveStepState(task, stepKey)} />
      {stepKey === "step4" && <StepProgress state={task.workflow?.step4_select || deriveStepState(task, "step4_select")} label="选择最终图" />}
    </section>
  );
}

function deriveStepState(task, stepKey) {
  const videos = allVideos(task);
  if (stepKey === "step1") {
    const total = task.items.length * task.search_video_count_per_product;
    return { status: videos.length >= total ? "completed" : "not_started", processed: videos.length, total, message: "" };
  }
  if (stepKey === "step2") {
    const processed = videos.filter((video) => video.classification_result).length;
    return { status: processed && processed === videos.length ? "completed" : "not_started", processed, total: videos.length, message: "" };
  }
  if (stepKey === "step3") return { status: task.summary_result ? "completed" : "not_started", processed: task.summary_result ? 1 : 0, total: 1, message: "" };
  if (stepKey === "step4") return { status: task.remix_candidates?.length ? "completed" : "not_started", processed: task.remix_candidates?.length || 0, total: 5, message: "" };
  if (stepKey === "step4_select") return { status: task.selected_remix ? "completed" : "not_started", processed: task.selected_remix ? 1 : 0, total: 1, message: "" };
  if (stepKey === "step5") return { status: task.avatar_result ? "completed" : "not_started", processed: task.avatar_result ? 1 : 0, total: 1, message: "" };
  return { status: task.profile_result ? "completed" : "not_started", processed: task.profile_result ? 1 : 0, total: 1, message: "" };
}

function StepProgress({ state, label }) {
  const status = state?.status || "not_started";
  const total = state?.total || 0;
  const processed = state?.processed || 0;
  const percent = total ? Math.min(100, Math.round((processed / total) * 100)) : 0;
  return (
    <div className="progress-wrap">
      <div className="progress-head">
        <span className={`status-pill ${status}`}>{label ? `${label}：` : ""}{statusText(status)}</span>
        <span>{processed}/{total}</span>
      </div>
      <div className="progress-track">
        <div className="progress-bar" style={{ width: `${percent}%` }} />
      </div>
      {state?.message && <p>{state.message}</p>}
    </div>
  );
}

function statusText(status) {
  return {
    not_started: "未运行",
    running: "运行中",
    completed: "已完成",
    failed: "失败",
  }[status] || status;
}

function StepActions(props) {
  const { stepKey, task, busy, runRequest } = props;
  if (stepKey === "step1") {
    return (
      <div className="step-actions">
        <button className="primary" disabled={busy === "step1"} onClick={() => runRequest("step1", `/tasks/${task.id}/import-fastmose-videos`, { limit: 100, videos_per_product: 10, min_videos_per_original_blogger: 2, max_frames: 5, overwrite: true, extract_missing_frames: true })}>
          {busy === "step1" ? <Loader2 className="spin" size={16} /> : <Database size={16} />} 运行 Step 1
        </button>
      </div>
    );
  }
  if (stepKey === "step2") {
    return <RunButton busy={busy} name="step2" label="运行 Step 2" onClick={() => runRequest("step2", `/tasks/${task.id}/analyze-videos`)} />;
  }
  if (stepKey === "step3") {
    return <RunButton busy={busy} name="step3" label="运行 Step 3" onClick={() => runRequest("step3", `/tasks/${task.id}/summarize`)} />;
  }
  if (stepKey === "step4") {
    return (
      <div className="step-actions stacked">
        <label>
          Remix 参考图 URL
          <textarea value={props.refs} onChange={(e) => props.setRefs(e.target.value)} />
        </label>
        <button className="primary" disabled={busy === "step4"} onClick={() => runRequest("step4", `/tasks/${task.id}/remix`, { reference_image_urls: lines(props.refs), candidate_count: 5 })}>
          {busy === "step4" ? <Loader2 className="spin" size={16} /> : <Sparkles size={16} />} 运行 Step 4：Nano 生成 5 张四拼图
        </button>
        <label>
          候选四拼图 URL（可留空，默认使用上方 5 张候选）
          <textarea value={props.candidateImages} onChange={(e) => props.setCandidateImages(e.target.value)} />
        </label>
        <button className="ghost" disabled={busy === "step4_select"} onClick={() => runRequest("step4_select", `/tasks/${task.id}/select-remix`, { candidate_image_urls: lines(props.candidateImages) })}>
          {busy === "step4_select" ? <Loader2 className="spin" size={16} /> : <CheckCircle2 size={16} />} AI 选择最终四拼图
        </button>
      </div>
    );
  }
  if (stepKey === "step5") {
    return (
      <div className="step-actions">
        <input value={props.selectedImage} onChange={(e) => props.setSelectedImage(e.target.value)} placeholder="最终四拼图 URL，可留空" />
        <button className="primary" disabled={busy === "step5"} onClick={() => runRequest("step5", `/tasks/${task.id}/avatar`, { selected_image_url: props.selectedImage || null })}>
          {busy === "step5" ? <Loader2 className="spin" size={16} /> : <Bot size={16} />} 运行 Step 5
        </button>
      </div>
    );
  }
  return (
    <div className="step-actions">
      <input value={props.selectedImage} onChange={(e) => props.setSelectedImage(e.target.value)} placeholder="最终四拼图 URL，可留空" />
      <button className="primary" disabled={busy === "step6"} onClick={() => runRequest("step6", `/tasks/${task.id}/profile`, { selected_image_url: props.selectedImage || null })}>
        {busy === "step6" ? <Loader2 className="spin" size={16} /> : <UserRound size={16} />} 运行 Step 6
      </button>
    </div>
  );
}

function RunButton({ busy, name, label, onClick }) {
  return (
    <div className="step-actions">
      <button className="primary" disabled={busy === name} onClick={onClick}>
        {busy === name ? <Loader2 className="spin" size={16} /> : <PlayCircle size={16} />} {label}
      </button>
    </div>
  );
}

function ProductRows({ task, refreshTask, setError }) {
  const [uploads, setUploads] = useState({});
  const [views, setViews] = useState({});
  const [busy, setBusy] = useState("");

  const chooseVideos = (productId, files) => {
    const selected = Array.from(files || []).slice(0, 10);
    setUploads((current) => ({ ...current, [productId]: selected }));
    setViews((current) => ({
      ...current,
      [productId]: selected.map((_, index) => current[productId]?.[index] || ""),
    }));
  };

  const updateView = (productId, index, value) => {
    setViews((current) => {
      const next = [...(current[productId] || [])];
      next[index] = value;
      return { ...current, [productId]: next };
    });
  };

  const saveVideos = async (productId) => {
    const files = uploads[productId] || [];
    const viewValues = views[productId] || [];
    if (!files.length) {
      setError("请先选择视频");
      return;
    }
    if (files.length > 10) {
      setError("每个商品最多一次保存 10 个视频");
      return;
    }
    if (viewValues.some((value) => value === "" || Number(value) < 0)) {
      setError("请为每个视频填写 view");
      return;
    }
    setBusy(productId);
    setError("");
    try {
      const form = new FormData();
      files.forEach((file, index) => {
        form.append("video_files", file);
        form.append("views", String(Number(viewValues[index] || 0)));
      });
      await request(`/tasks/${task.id}/products/${productId}/videos/batch`, { method: "POST", body: form });
      setUploads((current) => ({ ...current, [productId]: [] }));
      setViews((current) => ({ ...current, [productId]: [] }));
      await refreshTask(task.id);
    } catch (err) {
      setError(err.message);
      await refreshTask(task.id).catch(() => {});
    } finally {
      setBusy("");
    }
  };

  const markComplete = async (productId, value) => {
    setBusy(productId);
    setError("");
    try {
      await request(`/tasks/${task.id}/products/${productId}/complete`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_search_completed: value }),
      });
      await refreshTask(task.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  };

  return (
    <section className="step-section step1-workbench">
      <div className="section-title">
        <h3>商品与视频</h3>
        <span>{allVideos(task).length} 条视频</span>
      </div>
      <div className="step1-product-list">
        {task.items.map((item) => {
          const selectedFiles = uploads[item.product_id] || [];
          const selectedViews = views[item.product_id] || [];
          return (
            <div className="step1-product-row" key={item.product_id}>
              <div className="step1-product-image">
                <img src={item.product_image} alt={item.product_id} />
                <strong>{item.product_id}</strong>
                <span>{item.videos.length}/10 条视频</span>
                <button className={item.is_search_completed ? "done" : "ghost"} onClick={() => markComplete(item.product_id, !item.is_search_completed)} disabled={busy === item.product_id}>
                  <CheckCircle2 size={15} /> {item.is_search_completed ? "已完成" : "完成"}
                </button>
              </div>

              <div className="step1-video-area">
                <div className="step1-upload-panel">
                  <label>
                    上传该商品视频（最多 10 个）
                    <input type="file" accept="video/mp4,video/*" multiple onChange={(e) => chooseVideos(item.product_id, e.target.files)} />
                  </label>
                  {selectedFiles.length > 0 && (
                    <div className="upload-draft-list">
                      {selectedFiles.map((file, index) => (
                        <label key={`${file.name}-${index}`}>
                          <span>{file.name}</span>
                          <input type="number" min="0" placeholder="view" value={selectedViews[index] || ""} onChange={(e) => updateView(item.product_id, index, e.target.value)} />
                        </label>
                      ))}
                    </div>
                  )}
                  <button className="primary" onClick={() => saveVideos(item.product_id)} disabled={busy === item.product_id || !selectedFiles.length}>
                    {busy === item.product_id ? <Loader2 className="spin" size={16} /> : <Save size={16} />} 保存并抽帧
                  </button>
                </div>

                <div className="step1-video-grid">
                  {item.videos.map((video) => <Step1VideoCard video={video} key={video.video_id} />)}
                  {!item.videos.length && <div className="image-empty">暂无视频</div>}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Step1VideoCard({ video }) {
  const videoUrl = playableVideoUrl(video);
  const displayUrl = video.source_url || video.video_file;
  const frames = video.frames || [];
  const title = video.source_blogger?.name || video.video_title || video.video_id;
  return (
    <div className="step1-video-card">
      <div className="video-preview-wrap">
        {videoUrl ? (
          <video src={videoUrl} controls preload="metadata" />
        ) : (
          <a className="video-link-preview" href={displayUrl} target="_blank" rel="noreferrer">
            {frameUrl(frames[0]) ? <img src={frameUrl(frames[0])} alt={title} /> : <span>点击打开视频</span>}
          </a>
        )}
        <span className="view-badge">view {video.view || 0}</span>
      </div>
      <div className="step1-video-detail">
        <a href={displayUrl} target="_blank" rel="noreferrer">{title}</a>
        <span>{frames.length} 帧{video.frames_source ? ` · ${video.frames_source}` : ""}</span>
        {video.frame_error && <p className="frame-error">抽帧失败：{shortText(video.frame_error, 120)}</p>}
        <div className="step1-frame-strip">
          {frames.slice(0, 6).map((frame, index) => (
            <a key={`${video.video_id}-${index}`} href={frameUrl(frame)} target="_blank" rel="noreferrer">
              <img src={frameUrl(frame)} alt={`${video.video_id}-${index}`} />
            </a>
          ))}
          {!frames.length && <div className="image-empty small">暂无抽帧</div>}
        </div>
      </div>
    </div>
  );
}

function buildStepInput(stepKey, task, refs, candidateImages, selectedImage) {
  const videos = allVideos(task);
  if (stepKey === "step1") {
    return {
      creator_count: task.creator_count,
      product_count: task.items.length,
      target_videos_per_product: task.search_video_count_per_product,
      product_images: task.items.map((item) => ({ product_id: item.product_id, product_image: item.product_image })),
    };
  }
  if (stepKey === "step2") {
    return videos.map((video) => ({
      video_id: video.video_id,
      product_id: video.product_id,
      view: video.view,
      video_file: video.video_file,
      frames: (video.frames || []).map((frame) => frame.url || frame.path),
    }));
  }
  if (stepKey === "step3") {
    return videos.map((video) => ({
      id: video.video_id,
      product_id: video.product_id,
      view: video.view,
      photos: (video.frames || []).map((frame) => frame.url || frame.path),
      classification: video.classification_result,
    }));
  }
  if (stepKey === "step4") {
    return { previous_step_output: task.summary_result, reference_image_urls: lines(refs), candidate_count: 5, candidate_image_urls_for_selection: lines(candidateImages) };
  }
  if (stepKey === "step5") {
    return { previous_step_output: task.selected_remix, summary_result: task.summary_result, selected_image_url: selectedImage || task.selected_remix?.selected_image || "" };
  }
  return { previous_step_output: task.avatar_result, selected_remix: task.selected_remix, summary_result: task.summary_result, selected_image_url: selectedImage || task.selected_remix?.selected_image || "" };
}

function buildStepOutput(stepKey, task) {
  const videos = allVideos(task);
  if (stepKey === "step1") {
    return {
      import_result: task.fastmose_import_result,
      items: task.items.map((item) => ({
        product_id: item.product_id,
        is_search_completed: item.is_search_completed,
        videos: item.videos.map((video) => ({
          video_id: video.video_id,
          view: video.view,
          source_blogger: video.source_blogger,
          frames: (video.frames || []).map((frame) => frame.url || frame.path),
        })),
      })),
    };
  }
  if (stepKey === "step2") {
    return videos.map((video) => ({ video_id: video.video_id, product_id: video.product_id, classification_result: video.classification_result }));
  }
  if (stepKey === "step3") return task.summary_result;
  if (stepKey === "step4") return { remix_result: task.remix_result, remix_candidates: task.remix_candidates, selected_remix: task.selected_remix };
  if (stepKey === "step5") return { avatar_image_url: task.avatar_image_url, avatar_result: task.avatar_result };
  return task.profile_result;
}

function PromptSettings() {
  const [prompts, setPrompts] = useState([]);
  const [selected, setSelected] = useState(null);
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");

  const load = async () => {
    const data = await request("/prompts");
    setPrompts(data.prompts);
    if (!selected && data.prompts.length) {
      setSelected(data.prompts[0]);
      setContent(data.prompts[0].content);
    }
  };

  useEffect(() => {
    load().catch((err) => setMessage(err.message));
  }, []);

  const choose = (prompt) => {
    setSelected(prompt);
    setContent(prompt.content);
    setMessage("");
  };

  const save = async () => {
    if (!selected) return;
    setBusy("save");
    setMessage("");
    try {
      const data = await request(`/prompts/${selected.key}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content }),
      });
      setSelected(data.prompt);
      await load();
      setMessage("已保存");
    } catch (err) {
      setMessage(err.message);
    } finally {
      setBusy("");
    }
  };

  const reset = async () => {
    setBusy("reset");
    setMessage("");
    try {
      const data = await request("/prompts/reset", { method: "POST" });
      setPrompts(data.prompts);
      setSelected(data.prompts[0]);
      setContent(data.prompts[0].content);
      setMessage("已恢复 PRD 默认 Prompt");
    } catch (err) {
      setMessage(err.message);
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="workspace">
      <header className="page-header">
        <div>
          <h1>Prompt 配置</h1>
          <p>默认 Prompt 从 PRD 自动加载，可在这里逐个修改并保存。</p>
        </div>
        <button className="ghost" onClick={reset} disabled={busy === "reset"}>
          <RefreshCcw size={16} /> 恢复默认
        </button>
      </header>
      {message && <div className="notice">{message}</div>}
      <div className="prompt-layout">
        <section className="panel prompt-list">
          {prompts.map((prompt) => (
            <button key={prompt.key} className={selected?.key === prompt.key ? "prompt-tab active" : "prompt-tab"} onClick={() => choose(prompt)}>
              <strong>Prompt {prompt.number}</strong>
              <span>{prompt.title}</span>
            </button>
          ))}
        </section>
        <section className="panel editor-panel">
          {selected && (
            <>
              <div className="panel-title">
                <h2>{selected.title}</h2>
                <span>{selected.key}</span>
              </div>
              <textarea className="prompt-editor" value={content} onChange={(e) => setContent(e.target.value)} />
              <button className="primary" onClick={save} disabled={busy === "save"}>
                {busy === "save" ? <Loader2 className="spin" size={16} /> : <Save size={16} />} 保存 Prompt
              </button>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
