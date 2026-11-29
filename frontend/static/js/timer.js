const RING_CIRCUMFERENCE = 603.18;
let totalDurationSeconds = 1500;
let time = 1500;
let interval = null;
let isRunning = false;
let currentMode = 'focus';
let currentModeMinutes = 25;
let cachedTasks = [];

window.addEventListener('DOMContentLoaded', () => {
  initModeSwitcher();
  loadTasksDropdown();
  loadDashboardMiniStats();
  syncActiveTaskUI();
  updateTimerDisplay();
});

function formatTime(seconds) {
  const safeSeconds = Math.max(0, Number(seconds) || 0);
  const mins = Math.floor(safeSeconds / 60);
  const secs = safeSeconds % 60;
  return `${mins}:${String(secs).padStart(2, '0')}`;
}

function updateTimerDisplay() {
  const timerEl = document.getElementById('timer');
  if (timerEl) {
    timerEl.innerText = formatTime(time);
  }

  const ringEl = document.getElementById('ringProgress');
  if (ringEl && totalDurationSeconds > 0) {
    const fractionRemaining = Math.max(0, Math.min(1, time / totalDurationSeconds));
    const offset = RING_CIRCUMFERENCE * (1 - fractionRemaining);
    ringEl.style.strokeDashoffset = String(offset.toFixed(2));
  }
}

function syncActiveTaskUI() {
  const taskId = localStorage.getItem('activeTaskId');
  const taskTitle = localStorage.getItem('activeTaskTitle');
  const taskPill = document.getElementById('taskPill');

  if (taskPill) {
    if (taskId && taskTitle) {
      taskPill.textContent = `🎯 ${taskTitle}`;
      taskPill.title = `Working on: ${taskTitle}`;
      taskPill.classList.remove('ghost');
    } else {
      taskPill.textContent = 'No task selected';
      taskPill.title = 'No task selected';
      taskPill.classList.add('ghost');
    }
  }

  if (typeof window.syncTopbarActiveTask === 'function') {
    window.syncTopbarActiveTask();
  }
}

function initModeSwitcher() {
  const modeButtons = document.querySelectorAll('.mode-switch .mode');
  modeButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      if (isRunning) {
        pause();
      }
      modeButtons.forEach(b => {
        b.classList.remove('active');
        b.setAttribute('aria-selected', 'false');
      });
      btn.classList.add('active');
      btn.setAttribute('aria-selected', 'true');

      currentMode = btn.getAttribute('data-mode') || 'focus';
      currentModeMinutes = parseInt(btn.getAttribute('data-min'), 10) || 25;
      const modeLabel = btn.getAttribute('data-label') || 'Focus Session';

      totalDurationSeconds = currentModeMinutes * 60;
      time = totalDurationSeconds;

      const labelEl = document.getElementById('timerLabel');
      if (labelEl) labelEl.textContent = modeLabel;

      const sessionPill = document.getElementById('sessionPill');
      if (sessionPill) sessionPill.textContent = `${currentModeMinutes} min goal`;

      const startBtnText = document.getElementById('startBtnText');
      if (startBtnText) startBtnText.textContent = 'Start';

      const startBtn = document.getElementById('startBtn');
      const pauseBtn = document.getElementById('pauseBtn');
      if (startBtn) startBtn.disabled = false;
      if (pauseBtn) pauseBtn.disabled = true;

      updateTimerDisplay();
    });
  });
}

async function loadDashboardMiniStats() {
  try {
    const response = await fetch('/api/analytics/');
    if (!response.ok) return;
    const data = await response.json();

    const sessionsEl = document.getElementById('todaySessions');
    const minutesEl = document.getElementById('todayMinutes');
    const completedEl = document.getElementById('todayCompleted');

    if (sessionsEl) sessionsEl.textContent = String(data.total_sessions || 0);
    if (minutesEl) minutesEl.textContent = `${data.total_minutes || 0}m`;
    if (completedEl) completedEl.textContent = String(data.tasks_completed || 0);
  } catch (error) {
    console.error('Error loading mini stats:', error);
  }
}

async function loadTasksDropdown() {
  try {
    const response = await fetch('/api/tasks/');
    if (!response.ok) return;
    const tasks = await response.json();
    cachedTasks = Array.isArray(tasks) ? tasks : [];

    const select = document.getElementById('taskSelect');
    if (!select) return;
    select.innerHTML = '<option value="">Select a task (optional)</option>';

    cachedTasks.forEach(task => {
      if (!task.completed) {
        const option = document.createElement('option');
        option.value = String(task.id);
        const done = task.completed_pomodoros || 0;
        const req = task.required_pomodoros || 1;
        option.textContent = `${task.title} (${done}/${req} 🍅)`;
        select.appendChild(option);
      }
    });

    const activeTaskId = localStorage.getItem('activeTaskId');
    if (activeTaskId) {
      const matchingTask = cachedTasks.find(t => String(t.id) === String(activeTaskId) && !t.completed);
      if (matchingTask) {
        select.value = String(matchingTask.id);
        localStorage.setItem('activeTaskTitle', matchingTask.title);
      } else {
        localStorage.removeItem('activeTaskId');
        localStorage.removeItem('activeTaskTitle');
      }
      syncActiveTaskUI();
    }

    select.onchange = (e) => {
      const selectedId = e.target.value;
      if (selectedId) {
        const selectedTask = cachedTasks.find(t => String(t.id) === String(selectedId));
        if (selectedTask) {
          localStorage.setItem('activeTaskId', String(selectedTask.id));
          localStorage.setItem('activeTaskTitle', selectedTask.title);
        }
      } else {
        localStorage.removeItem('activeTaskId');
        localStorage.removeItem('activeTaskTitle');
      }
      syncActiveTaskUI();
    };
  } catch (error) {
    console.error('Error loading tasks:', error);
  }
}

function start() {
  if (isRunning) return;
  isRunning = true;

  const startBtn = document.getElementById('startBtn') || document.querySelector('button[onclick="start()"]');
  const pauseBtn = document.getElementById('pauseBtn') || document.querySelector('button[onclick="pause()"]');
  const startBtnText = document.getElementById('startBtnText');

  if (startBtn) startBtn.disabled = true;
  if (pauseBtn) pauseBtn.disabled = false;
  if (startBtnText) startBtnText.textContent = 'Running…';

  interval = setInterval(() => {
    time--;
    updateTimerDisplay();

    if (time <= 0) {
      complete();
    }
  }, 1000);
}

function pause() {
  if (!isRunning) return;
  clearInterval(interval);
  interval = null;
  isRunning = false;

  const startBtn = document.getElementById('startBtn') || document.querySelector('button[onclick="start()"]');
  const pauseBtn = document.getElementById('pauseBtn') || document.querySelector('button[onclick="pause()"]');
  const startBtnText = document.getElementById('startBtnText');

  if (startBtn) startBtn.disabled = false;
  if (pauseBtn) pauseBtn.disabled = true;
  if (startBtnText) {
    startBtnText.textContent = time < totalDurationSeconds ? 'Resume' : 'Start';
  }
}

function reset() {
  clearInterval(interval);
  interval = null;
  isRunning = false;
  time = totalDurationSeconds;

  const startBtn = document.getElementById('startBtn') || document.querySelector('button[onclick="start()"]');
  const pauseBtn = document.getElementById('pauseBtn') || document.querySelector('button[onclick="pause()"]');
  const startBtnText = document.getElementById('startBtnText');

  if (startBtn) startBtn.disabled = false;
  if (pauseBtn) pauseBtn.disabled = true;
  if (startBtnText) startBtnText.textContent = 'Start';

  updateTimerDisplay();
}

function showTimerCompletionBanner(message) {
  const banner = document.getElementById('timerStatusBanner');
  const textEl = document.getElementById('timerStatusText');
  if (banner && textEl) {
    textEl.textContent = message;
    banner.style.display = 'flex';
  }
}

async function complete() {
  clearInterval(interval);
  interval = null;
  isRunning = false;

  const startBtn = document.getElementById('startBtn') || document.querySelector('button[onclick="start()"]');
  const pauseBtn = document.getElementById('pauseBtn') || document.querySelector('button[onclick="pause()"]');
  const resetBtn = document.getElementById('resetBtn') || document.querySelector('button[onclick="reset()"]');
  const startBtnText = document.getElementById('startBtnText');

  if (startBtn) startBtn.disabled = false;
  if (pauseBtn) pauseBtn.disabled = true;
  if (resetBtn) resetBtn.disabled = false;
  if (startBtnText) startBtnText.textContent = 'Start';

  try {
    await fetch('/api/pomodoro/save/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ duration: currentModeMinutes })
    });

    const taskId = localStorage.getItem('activeTaskId');
    const taskTitle = localStorage.getItem('activeTaskTitle');
    if (taskId && currentMode === 'focus') {
      const response = await fetch('/api/tasks/');
      const tasks = await response.json();
      const currentTask = Array.isArray(tasks) ? tasks.find(t => String(t.id) === String(taskId)) : null;

      if (currentTask) {
        await fetch(`/api/tasks/${taskId}/`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            completed_pomodoros: (currentTask.completed_pomodoros || 0) + 1
          })
        });
      }
    }

    const doneMsg = taskTitle
      ? `Pomodoro completed for "${taskTitle}"! (+${currentModeMinutes}m logged)`
      : `Pomodoro session completed! (+${currentModeMinutes}m logged)`;
    showTimerCompletionBanner(doneMsg);

    time = totalDurationSeconds;
    updateTimerDisplay();
    await loadTasksDropdown();
    await loadDashboardMiniStats();
    if (typeof window.refreshSidebarStats === 'function') {
      window.refreshSidebarStats();
    }
  } catch (error) {
    console.error('Error completing pomodoro:', error);
  }
}
