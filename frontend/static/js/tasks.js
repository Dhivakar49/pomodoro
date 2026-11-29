let allTasks = [];
let currentTaskFilter = 'all';

function escapeTaskHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function showTaskBanner(message, type = 'info') {
  const banner = document.getElementById('taskStatusBanner');
  const textEl = document.getElementById('taskStatusText');
  if (!banner || !textEl) return;

  banner.className = `status-banner ${type}`;
  textEl.textContent = message;
  banner.style.display = 'flex';
}

function hideTaskBanner() {
  const banner = document.getElementById('taskStatusBanner');
  if (banner) banner.style.display = 'none';
}

function isSameLocalDay(dateStr) {
  if (!dateStr) return false;
  const parts = String(dateStr).split('-');
  if (parts.length !== 3) return false;
  const now = new Date();
  return (
    Number(parts[0]) === now.getFullYear() &&
    Number(parts[1]) === now.getMonth() + 1 &&
    Number(parts[2]) === now.getDate()
  );
}

function isPastDueDate(dateStr) {
  if (!dateStr) return false;
  const parts = String(dateStr).split('-');
  if (parts.length !== 3) return false;
  const due = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]), 23, 59, 59);
  return due < new Date() && !isSameLocalDay(dateStr);
}

function formatDueDate(dateStr) {
  if (!dateStr) return '';
  const parts = String(dateStr).split('-');
  if (parts.length !== 3) return dateStr;
  const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function updateFilterCounts() {
  const countAll = document.getElementById('countAll');
  const countHigh = document.getElementById('countHigh');
  const countToday = document.getElementById('countToday');
  const countCompleted = document.getElementById('countCompleted');

  if (countAll) countAll.textContent = String(allTasks.length);
  if (countHigh) {
    countHigh.textContent = String(allTasks.filter(t => (t.priority || '').toLowerCase() === 'high' && !t.completed).length);
  }
  if (countToday) {
    countToday.textContent = String(allTasks.filter(t => isSameLocalDay(t.due_date)).length);
  }
  if (countCompleted) {
    countCompleted.textContent = String(allTasks.filter(t => Boolean(t.completed)).length);
  }
}

function getFilteredTasks() {
  if (currentTaskFilter === 'high') {
    return allTasks.filter(t => (t.priority || '').toLowerCase() === 'high' && !t.completed);
  }
  if (currentTaskFilter === 'today') {
    return allTasks.filter(t => isSameLocalDay(t.due_date));
  }
  if (currentTaskFilter === 'completed') {
    return allTasks.filter(t => Boolean(t.completed));
  }
  return allTasks;
}

async function addTask() {
  const taskName = document.getElementById('taskName');
  const taskPomodoros = document.getElementById('taskPomodoros');
  const taskPriority = document.getElementById('taskPriority');
  const taskDueDate = document.getElementById('taskDueDate');
  const addBtn = document.getElementById('addTaskBtn');

  if (!taskName || !taskName.value.trim()) {
    showTaskBanner('Please enter a task name before adding.', 'warning');
    if (taskName) taskName.focus();
    return;
  }

  hideTaskBanner();
  if (addBtn) addBtn.disabled = true;

  try {
    const taskData = {
      title: taskName.value.trim(),
      required_pomodoros: Math.max(1, parseInt(taskPomodoros.value, 10) || 1),
      priority: taskPriority ? taskPriority.value : 'medium',
      due_date: taskDueDate && taskDueDate.value ? taskDueDate.value : null
    };

    const response = await fetch('/api/tasks/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(taskData)
    });

    if (response.ok) {
      taskName.value = '';
      if (taskPomodoros) taskPomodoros.value = '1';
      if (taskPriority) taskPriority.value = 'medium';
      if (taskDueDate) taskDueDate.value = '';
      showTaskBanner(`Added task "${taskData.title}".`, 'success');
      await loadTasks();
    } else {
      const error = await response.json().catch(() => ({}));
      showTaskBanner('Error: ' + (error.error || 'Failed to add task'), 'error');
    }
  } catch (error) {
    console.error('Error adding task:', error);
    showTaskBanner('Error adding task: ' + error.message, 'error');
  } finally {
    if (addBtn) addBtn.disabled = false;
  }
}

function renderTaskList() {
  const taskList = document.getElementById('taskList');
  if (!taskList) return;
  taskList.innerHTML = '';

  updateFilterCounts();
  const filtered = getFilteredTasks();

  if (allTasks.length === 0) {
    taskList.innerHTML = `
      <li class="empty-state">
        <div class="empty-state-ico">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 11l3 3L22 4"></path><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path></svg>
        </div>
        <div class="empty-state-title">No tasks in your backlog yet</div>
        <p class="empty-state-sub">Add your first study or project task above and start tracking your 25-minute Pomodoro sessions.</p>
      </li>
    `;
    return;
  }

  if (filtered.length === 0) {
    taskList.innerHTML = `
      <li class="empty-state">
        <div class="empty-state-title">No tasks match the selected filter</div>
        <p class="empty-state-sub">Switch back to the "All" filter tab to view your other tasks.</p>
      </li>
    `;
    return;
  }

  filtered.forEach(task => {
    const li = document.createElement('li');
    li.className = `task-card ${task.completed ? 'is-completed' : ''}`.trim();

    const completedPomodoros = Math.max(0, Number(task.completed_pomodoros) || 0);
    const requiredPomodoros = Math.max(1, Number(task.required_pomodoros) || 1);
    const progressPct = Math.min(100, Math.round((completedPomodoros / requiredPomodoros) * 100));

    const priorityKey = (task.priority || 'medium').toLowerCase();
    const badgeClass = priorityKey === 'high' ? 'badge-high' : priorityKey === 'low' ? 'badge-low' : 'badge-medium';

    let dueDateHTML = '';
    if (task.due_date) {
      const overdue = !task.completed && isPastDueDate(task.due_date);
      const dueToday = !task.completed && isSameLocalDay(task.due_date);
      const dueLabel = overdue
        ? `Overdue · ${formatDueDate(task.due_date)}`
        : dueToday
        ? `Due Today · ${formatDueDate(task.due_date)}`
        : `Due ${formatDueDate(task.due_date)}`;
      dueDateHTML = `
        <span class="task-due-badge ${overdue ? 'overdue' : ''}">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>
          <span>${escapeTaskHtml(dueLabel)}</span>
        </span>
      `;
    }

    const safeTitleAttr = escapeTaskHtml(task.title);

    li.innerHTML = `
      <div class="task-card-main">
        <div class="task-header-row">
          <span class="task-title ${task.completed ? 'completed' : ''}">${escapeTaskHtml(task.title)}</span>
          <div class="task-meta-pills">
            <span class="badge ${badgeClass}">${escapeTaskHtml(priorityKey.toUpperCase())}</span>
            ${task.completed ? '<span class="badge badge-low">Done</span>' : ''}
            ${dueDateHTML}
          </div>
        </div>

        <div class="task-progress-row">
          <div class="task-pomo-info">
            <span>🍅 ${completedPomodoros} / ${requiredPomodoros} Pomodoros</span>
            ${!task.completed ? `
              <button type="button" class="btn btn-ghost btn-xs" onclick="incrementPomodoro(${Number(task.id)}, ${completedPomodoros})" title="Log +1 completed Pomodoro">
                +1
              </button>
            ` : ''}
          </div>
          <div class="task-pomo-track">
            <div class="progress-bar-container" role="progressbar" aria-valuenow="${progressPct}" aria-valuemin="0" aria-valuemax="100">
              <div class="progress-bar ${progressPct >= 100 || task.completed ? 'complete' : ''}" style="width: ${progressPct}%"></div>
            </div>
          </div>
        </div>
      </div>

      <div class="task-actions">
        <button type="button" class="btn btn-primary btn-sm start-timer-btn" data-task-id="${Number(task.id)}" data-task-title="${safeTitleAttr}" ${task.completed ? 'disabled' : ''}>
          <svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>
          <span>Start Timer</span>
        </button>
        <button type="button" class="btn ${task.completed ? 'btn-secondary' : 'btn-success'} btn-sm" onclick="toggleTask(${Number(task.id)}, ${!task.completed})">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>
          <span>${task.completed ? 'Undo' : 'Complete'}</span>
        </button>
        <button type="button" class="btn btn-danger btn-sm" onclick="confirmDeleteTask(${Number(task.id)}, '${safeTitleAttr.replace(/&#39;/g, "\\'")}')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
          <span>Delete</span>
        </button>
      </div>
    `;

    const startBtn = li.querySelector('.start-timer-btn');
    if (startBtn) {
      startBtn.addEventListener('click', () => {
        startTimer(task.id, task.title);
      });
    }

    taskList.appendChild(li);
  });
}

async function loadTasks() {
  try {
    const response = await fetch('/api/tasks/');
    const data = await response.json();
    allTasks = Array.isArray(data) ? data : [];
    renderTaskList();
    if (typeof window.refreshSidebarStats === 'function') {
      window.refreshSidebarStats();
    }
  } catch (error) {
    console.error('Error loading tasks:', error);
    const taskList = document.getElementById('taskList');
    if (taskList) {
      taskList.innerHTML = '<li class="status-banner error">Error loading tasks. Please refresh the page.</li>';
    }
  }
}

async function toggleTask(taskId, completed) {
  try {
    const response = await fetch(`/api/tasks/${taskId}/`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ completed: completed })
    });

    if (response.ok) {
      await loadTasks();
    }
  } catch (error) {
    console.error('Error toggling task:', error);
    showTaskBanner('Could not update task status.', 'error');
  }
}

function confirmDeleteTask(taskId, taskTitle) {
  if (typeof window.confirmAction === 'function') {
    window.confirmAction({
      title: 'Delete task?',
      message: `Are you sure you want to delete "${taskTitle || 'this task'}"? This action cannot be undone.`,
      confirmLabel: 'Delete task',
      onConfirm: () => deleteTask(taskId)
    });
  } else {
    deleteTask(taskId);
  }
}

async function deleteTask(taskId) {
  try {
    const response = await fetch(`/api/tasks/${taskId}/`, {
      method: 'DELETE'
    });

    if (response.ok) {
      if (String(localStorage.getItem('activeTaskId')) === String(taskId)) {
        localStorage.removeItem('activeTaskId');
        localStorage.removeItem('activeTaskTitle');
        if (typeof window.syncTopbarActiveTask === 'function') {
          window.syncTopbarActiveTask();
        }
      }
      await loadTasks();
    }
  } catch (error) {
    console.error('Error deleting task:', error);
    showTaskBanner('Error deleting task.', 'error');
  }
}

async function incrementPomodoro(taskId, currentPomodoros) {
  try {
    const response = await fetch(`/api/tasks/${taskId}/`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ completed_pomodoros: currentPomodoros + 1 })
    });

    if (response.ok) {
      await loadTasks();
    }
  } catch (error) {
    console.error('Error incrementing pomodoro:', error);
  }
}

function startTimer(taskId, taskTitle) {
  localStorage.setItem('activeTaskId', taskId);
  localStorage.setItem('activeTaskTitle', taskTitle);
  window.location.href = '/';
}

window.addEventListener('DOMContentLoaded', () => {
  // Bind Enter key on task name and pomodoros input
  ['taskName', 'taskPomodoros'].forEach(id => {
    const input = document.getElementById(id);
    if (input) {
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          addTask();
        }
      });
    }
  });

  // Bind filter tabs
  const filterRow = document.getElementById('taskFilterRow');
  if (filterRow) {
    filterRow.querySelectorAll('.chip').forEach(btn => {
      btn.addEventListener('click', () => {
        filterRow.querySelectorAll('.chip').forEach(b => {
          b.classList.remove('active');
          b.setAttribute('aria-selected', 'false');
        });
        btn.classList.add('active');
        btn.setAttribute('aria-selected', 'true');
        currentTaskFilter = btn.getAttribute('data-filter') || 'all';
        renderTaskList();
      });
    });
  }

  loadTasks();
});
