function escapeAnalyticsHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

async function loadAnalytics() {
  try {
    const [analyticsRes, tasksRes, statsRes] = await Promise.all([
      fetch('/api/analytics/'),
      fetch('/api/tasks/').catch(() => null),
      fetch('/api/pomodoro/stats/').catch(() => null)
    ]);

    const data = analyticsRes && analyticsRes.ok ? await analyticsRes.json() : {};
    const tasks = tasksRes && tasksRes.ok ? await tasksRes.json() : [];
    const pomoStats = statsRes && statsRes.ok ? await statsRes.json() : {};

    const totalSessions = Number(data.total_sessions || 0);
    const totalMinutes = Number(data.total_minutes || 0);
    const tasksCompleted = Number(data.tasks_completed || 0);

    const sessionsEl = document.getElementById('totalSessions');
    const minutesEl = document.getElementById('totalMinutes');
    const tasksEl = document.getElementById('tasksCompleted');

    if (sessionsEl) sessionsEl.innerText = String(totalSessions);
    if (minutesEl) minutesEl.innerText = String(totalMinutes);
    if (tasksEl) tasksEl.innerText = String(tasksCompleted);

    const hoursBadge = document.getElementById('hoursBadge');
    if (hoursBadge) {
      hoursBadge.textContent = `${(totalMinutes / 60).toFixed(1)} hrs`;
    }

    const minutesFoot = document.getElementById('minutesFoot');
    if (minutesFoot) {
      const avg = totalSessions > 0 ? Math.round(totalMinutes / totalSessions) : 25;
      minutesFoot.textContent = totalSessions > 0
        ? `Avg ${avg} min per completed session`
        : 'Start a Pomodoro timer to log focus minutes';
    }

    const taskArray = Array.isArray(tasks) ? tasks : [];
    const totalTasks = taskArray.length;
    const completionPct = totalTasks > 0 ? Math.round((tasksCompleted / totalTasks) * 100) : 0;

    const completionRateBadge = document.getElementById('completionRateBadge');
    if (completionRateBadge) {
      completionRateBadge.textContent = `${completionPct}% done`;
    }

    const tasksFoot = document.getElementById('tasksFoot');
    if (tasksFoot) {
      tasksFoot.textContent = totalTasks > 0
        ? `${tasksCompleted} of ${totalTasks} total tasks completed`
        : 'No tasks created yet';
    }

    renderTaskBreakdown(taskArray, tasksCompleted);
    renderSubjectBreakdown(pomoStats, totalMinutes);
  } catch (error) {
    console.error('Analytics error:', error);
  }
}

function renderTaskBreakdown(tasks, completedCount) {
  const container = document.getElementById('taskBreakdown');
  if (!container) return;

  if (!Array.isArray(tasks) || tasks.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <div class="empty-state-title">No task data available yet</div>
        <p class="empty-state-sub">Create tasks on the Tasks page to see priority and Pomodoro completion breakdowns.</p>
      </div>
    `;
    return;
  }

  const total = tasks.length;
  const highTasks = tasks.filter(t => (t.priority || '').toLowerCase() === 'high').length;
  const medTasks = tasks.filter(t => (t.priority || 'medium').toLowerCase() === 'medium').length;
  const lowTasks = tasks.filter(t => (t.priority || '').toLowerCase() === 'low').length;

  const totalReqPomos = tasks.reduce((acc, t) => acc + Math.max(1, Number(t.required_pomodoros) || 1), 0);
  const totalDonePomos = tasks.reduce((acc, t) => acc + Math.max(0, Number(t.completed_pomodoros) || 0), 0);
  const pomoPct = totalReqPomos > 0 ? Math.min(100, Math.round((totalDonePomos / totalReqPomos) * 100)) : 0;
  const taskPct = total > 0 ? Math.min(100, Math.round((completedCount / total) * 100)) : 0;

  container.innerHTML = `
    <div class="breakdown-item">
      <div class="breakdown-row">
        <span class="breakdown-label">Overall Task Completion</span>
        <span class="breakdown-val">${completedCount} / ${total} (${taskPct}%)</span>
      </div>
      <div class="progress-bar-container">
        <div class="progress-bar complete" style="width: ${taskPct}%"></div>
      </div>
    </div>

    <div class="breakdown-item">
      <div class="breakdown-row">
        <span class="breakdown-label">Pomodoro Sprints Logged on Tasks</span>
        <span class="breakdown-val">🍅 ${totalDonePomos} / ${totalReqPomos} (${pomoPct}%)</span>
      </div>
      <div class="progress-bar-container">
        <div class="progress-bar" style="width: ${pomoPct}%"></div>
      </div>
    </div>

    <div class="breakdown-item">
      <div class="breakdown-row">
        <span class="breakdown-label"><span class="badge badge-high">High</span> Priority Tasks</span>
        <span class="breakdown-val">${highTasks} task${highTasks === 1 ? '' : 's'}</span>
      </div>
      <div class="breakdown-row" style="margin-top: 6px;">
        <span class="breakdown-label"><span class="badge badge-medium">Medium</span> Priority Tasks</span>
        <span class="breakdown-val">${medTasks} task${medTasks === 1 ? '' : 's'}</span>
      </div>
      <div class="breakdown-row" style="margin-top: 6px;">
        <span class="breakdown-label"><span class="badge badge-low">Low</span> Priority Tasks</span>
        <span class="breakdown-val">${lowTasks} task${lowTasks === 1 ? '' : 's'}</span>
      </div>
    </div>
  `;
}

function renderSubjectBreakdown(pomoStats, totalMinutes) {
  const container = document.getElementById('subjectBreakdown');
  if (!container) return;

  const subjects = pomoStats && Array.isArray(pomoStats.subjects) ? pomoStats.subjects : [];
  if (subjects.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <div class="empty-state-title">No focus sessions recorded yet</div>
        <p class="empty-state-sub">Complete a session on the Focus Timer page to track your focus time breakdown.</p>
      </div>
    `;
    return;
  }

  const maxMinutes = Math.max(1, ...subjects.map(s => Number(s.total_minutes) || 0), Number(totalMinutes) || 1);

  container.innerHTML = subjects.map(subj => {
    const name = escapeAnalyticsHtml(subj.subject__name || 'General');
    const mins = Number(subj.total_minutes || 0);
    const count = Number(subj.sessions || 0);
    const pct = Math.min(100, Math.max(6, Math.round((mins / maxMinutes) * 100)));

    return `
      <div class="breakdown-item">
        <div class="breakdown-row">
          <span class="breakdown-label">${name}</span>
          <span class="breakdown-val">${count} session${count === 1 ? '' : 's'} · ${mins}m</span>
        </div>
        <div class="progress-bar-container">
          <div class="progress-bar" style="width: ${pct}%"></div>
        </div>
      </div>
    `;
  }).join('');
}

window.addEventListener('DOMContentLoaded', loadAnalytics);
