/* SolarAgent AI — Corporate Admin, Sales CRM & Engineering Portal Controller */

(() => {
  'use strict';

  const TOKEN_KEY = 'solaragent_auth_token';
  const $ = (id) => document.getElementById(id);

  const state = {
    token: localStorage.getItem(TOKEN_KEY) || '',
    user: null,
    settings: null,
    projects: [],
    statusFilter: '',
    searchQuery: '',
    editingProject: null,
    chatProject: null,
    statusChart: null,
    powerChart: null,
  };

  function showToast(msg) {
    const el = $('portalToast');
    if (!el) return;
    el.textContent = msg;
    el.classList.remove('hidden');
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.add('hidden'), 3200);
  }

  async function apiFetch(url, options = {}) {
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    if (state.token) headers.Authorization = `Bearer ${state.token}`;
    const resp = await fetch(url, { ...options, headers });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `İşlem başarısız (${resp.status})`);
    }
    return data;
  }

  function initials(name) {
    return (name || 'SA')
      .split(' ')
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0].toUpperCase())
      .join('');
  }

  // ── Authentication Flow ──────────────────────────────────────────────
  async function performLogin(email, password) {
    const errBox = $('loginErrorBox');
    errBox.classList.add('hidden');
    $('btnLoginSubmit').disabled = true;
    try {
      const data = await apiFetch('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      state.token = data.token;
      localStorage.setItem(TOKEN_KEY, data.token);
      state.user = data.user;
      state.settings = data.company_settings;
      enterPortal();
      showToast(`Hoş geldiniz, ${state.user.full_name}`);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove('hidden');
    } finally {
      $('btnLoginSubmit').disabled = false;
    }
  }

  async function performLogout() {
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    state.token = '';
    state.user = null;
    localStorage.removeItem(TOKEN_KEY);
    $('portalView').classList.add('hidden');
    $('topUserBar').classList.add('hidden');
    $('topRoleBadge').classList.add('hidden');
    $('loginView').classList.remove('hidden');
  }

  function enterPortal() {
    const u = state.user;
    if (!u) return;

    $('loginView').classList.add('hidden');
    $('portalView').classList.remove('hidden');
    $('topUserBar').classList.remove('hidden');
    $('topRoleBadge').classList.remove('hidden');

    $('topUserName').textContent = u.full_name;
    $('topRoleBadge').textContent = u.role_label;
    $('sideAvatar').textContent = initials(u.full_name);
    $('sideFullName').textContent = u.full_name;
    $('sideTitle').textContent = u.title || u.role_label;

    const isAdmin = u.role === 'admin';
    document.querySelectorAll('.admin-only').forEach((el) => {
      el.classList.toggle('hidden', !isAdmin);
    });

    switchTab('projects');
    refreshDashboardAndProjects();
    if (isAdmin) refreshUsers();
  }

  function switchTab(tabKey) {
    document.querySelectorAll('#portalNav .ps-tab').forEach((b) => {
      b.classList.toggle('active', b.dataset.ptab === tabKey);
    });
    $('paneProjects').classList.toggle('hidden', tabKey !== 'projects');
    $('panePricing').classList.toggle('hidden', tabKey !== 'pricing');
    $('paneUsers').classList.toggle('hidden', tabKey !== 'users');
    $('paneAudit').classList.toggle('hidden', tabKey !== 'audit');
  }

  // ── Dashboard, Settings & CRM Rendering ──────────────────────────────
  async function refreshDashboardAndProjects() {
    try {
      const dash = await apiFetch('/api/admin/dashboard');
      state.settings = dash.company_settings;
      renderMetricsAndSettings(dash.metrics, dash.company_settings);
      if (state.user.role === 'admin') {
        renderAuditLogs(dash.audit_logs || []);
      }
      await loadProjectsList();
    } catch (err) {
      showToast(err.message);
    }
  }

  function renderMetricsAndSettings(m, s) {
    $('sideCompanyName').textContent = s.company_name;
    $('sideRateInfo').textContent = `Kur: 1$ = ${s.usd_try_rate} TL • Satış Maks: %${s.sales_max_discount_pct}`;

    $('mPipelineUsd').textContent = `$${Math.round(m.pipeline_usd).toLocaleString('tr-TR')}`;
    $('mTotalProjects').textContent = `${m.total_projects} kayıtlı proje`;
    $('mApprovedUsd').textContent = `$${Math.round(m.approved_usd).toLocaleString('tr-TR')}`;
    $('mApprovedCount').textContent = `${m.approved_count} onaylı sözleşme`;
    $('mTotalMwp').textContent = `${m.total_mwp.toLocaleString('tr-TR', { minimumFractionDigits: 2 })} MWp`;
    $('mTotalKwpSub').textContent = `${Math.round(m.total_kwp).toLocaleString('tr-TR')} kWp DC kapasite`;
    $('mRateVal').textContent = `${s.usd_try_rate} TL/$`;
    $('mActiveUsers').textContent = `${m.active_users} aktif ekip üyesi`;

    if ($('pendingApprovalCountBadge')) {
      const pCnt = m.pending_approval_count || 0;
      $('pendingApprovalCountBadge').textContent = String(pCnt);
      $('pendingApprovalCountBadge').classList.toggle('hidden', pCnt === 0);
    }

    // Populate Settings Form
    $('setCompanyName').value = s.company_name;
    $('setUsdTry').value = s.usd_try_rate;
    $('setMaxDiscount').value = s.sales_max_discount_pct;
    $('setEnabledWatts').value = s.enabled_panel_watts;
    $('setPhone').value = s.contact_phone || '';
    $('setEmail').value = s.contact_email || '';
    $('setLandSmall').value = s.tier_land_small_usd;
    $('setLand500kw').value = s.tier_land_500kw_usd;
    $('setLand2mw').value = s.tier_land_2mw_usd;
    $('setLand5mw').value = s.tier_land_5mw_usd;
    $('setRoofSmall').value = s.tier_roof_small_usd;
    $('setRoof250kw').value = s.tier_roof_250kw_usd;
    $('setRoof1mw').value = s.tier_roof_1mw_usd;
    $('settingsUpdatedMeta').textContent = `Son güncelleme: ${s.updated_at} (${s.updated_by})`;

    const isAdmin = state.user && state.user.role === 'admin';
    $('pricingReadonlyBadge').classList.toggle('hidden', isAdmin);
    $('btnSaveSettings').classList.toggle('hidden', !isAdmin);
    if ($('logoActionsWrap')) $('logoActionsWrap').classList.toggle('hidden', !isAdmin);
    document.querySelectorAll('#pricingForm input').forEach((inp) => {
      inp.disabled = !isAdmin;
    });

    // Logo preview state
    const hasLogo = Boolean(s.has_logo);
    if ($('companyLogoImg') && $('companyLogoPlaceholder')) {
      if (hasLogo) {
        $('companyLogoImg').src = `/api/company-logo?t=${Date.now()}`;
        $('companyLogoImg').classList.remove('hidden');
        $('companyLogoPlaceholder').classList.add('hidden');
      } else {
        $('companyLogoImg').classList.add('hidden');
        $('companyLogoPlaceholder').classList.remove('hidden');
      }
    }
    if ($('btnRemoveLogo')) $('btnRemoveLogo').classList.toggle('hidden', !(isAdmin && hasLogo));
  }

  function renderPortalCharts() {
    if (typeof Chart === 'undefined') return;
    const statusCanvas = $('crmStatusChart');
    const powerCanvas = $('crmPowerChart');
    if (!statusCanvas || !powerCanvas) return;

    const counts = {
      draft: 0,
      engineering_review: 0,
      proposal_sent: 0,
      pending_approval: 0,
      approved: 0,
      rejected: 0,
    };
    state.projects.forEach((p) => {
      if (counts[p.status] !== undefined) counts[p.status] += 1;
    });

    if (state.statusChart) state.statusChart.destroy();
    state.statusChart = new Chart(statusCanvas.getContext('2d'), {
      type: 'doughnut',
      data: {
        labels: ['Taslak', 'Mühendislik', 'Sunuldu', 'Onay Bekliyor', 'Onaylandı', 'İptal'],
        datasets: [{
          data: [counts.draft, counts.engineering_review, counts.proposal_sent, counts.pending_approval, counts.approved, counts.rejected],
          backgroundColor: ['#94A3B8', '#3B82F6', '#0EA5E9', '#F59E0B', '#10B981', '#EF4444'],
          borderWidth: 2,
          borderColor: '#FFFFFF',
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '62%',
        plugins: {
          legend: { position: 'right', labels: { boxWidth: 11, font: { size: 11 } } },
        },
      },
    });

    const topProjs = state.projects.slice(0, 7);
    if (state.powerChart) state.powerChart.destroy();
    state.powerChart = new Chart(powerCanvas.getContext('2d'), {
      type: 'bar',
      data: {
        labels: topProjs.map((p) => p.project_code),
        datasets: [
          {
            label: 'Kurulu Güç (kWp)',
            data: topProjs.map((p) => Math.round(p.system_kwp)),
            backgroundColor: '#1D4ED8',
            borderRadius: 5,
          },
          {
            label: 'Teklif (Bin $)',
            data: topProjs.map((p) => Math.round(p.capex_usd / 1000)),
            backgroundColor: '#F59E0B',
            borderRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'top', labels: { boxWidth: 11, font: { size: 11 } } },
        },
        scales: {
          y: { beginAtZero: true, grid: { color: '#F1F5F9' } },
          x: { grid: { display: false } },
        },
      },
    });
  }

  async function loadProjectsList() {
    const qs = new URLSearchParams();
    if (state.statusFilter) qs.set('status', state.statusFilter);
    if (state.searchQuery) qs.set('q', state.searchQuery);
    const data = await apiFetch(`/api/projects?${qs.toString()}`);
    state.projects = data.items || [];
    renderProjectsTable();
    renderPortalCharts();
  }

  function renderProjectsTable() {
    const tbody = $('projectsTableBody');
    if (!state.projects.length) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;color:#64748B;padding:1.8rem;">Bu filtreye uygun kayıtlı proje bulunamadı.</td></tr>';
      return;
    }

    const isAdmin = state.user && state.user.role === 'admin';
    const statusOpts = [
      ['draft', 'Taslak'],
      ['engineering_review', 'Mühendislik İncelemede'],
      ['proposal_sent', 'Teklif Sunuldu'],
      ['pending_approval', '⏳ Admin Onayı Bekliyor'],
      ['approved', '✅ Onaylandı / Sözleşme'],
      ['rejected', 'İptal'],
    ];

    tbody.innerHTML = '';
    state.projects.forEach((p) => {
      const tr = document.createElement('tr');
      const isLand = p.installation_type === 'land_parcel';
      const discHtml = p.discount_pct > 0 ? `<div class="disc-tag">-%${p.discount_pct} İndirimli</div>` : '';
      const trTxt = p.transformer_kva > 0 ? ` • ${p.transformer_kva} kVA TR` : '';
      const parcelTxt = p.parcel_label ? ` (${p.parcel_label})` : '';
      const msgCnt = p.message_count || 0;
      const isPending = p.status === 'pending_approval';

      const selectHtml = `<select class="status-select" data-pid="${p.id}">
        ${statusOpts.map(([val, lbl]) => {
          const lockOpt = (val === 'approved' && !isAdmin && p.status !== 'approved') ? 'disabled' : '';
          return `<option value="${val}" ${p.status === val ? 'selected' : ''} ${lockOpt}>${lbl}</option>`;
        }).join('')}
      </select>`;

      tr.innerHTML = `
        <td>
          <span class="code-pill">${p.project_code}</span>
          <div style="font-size:0.69rem;color:#64748B;margin-top:0.2rem;">${(p.updated_at || '').slice(0, 10)}</div>
        </td>
        <td>
          <strong>${p.title}</strong>
          <div style="font-size:0.76rem;color:#475569;">${p.customer_name} • ${p.city}${parcelTxt}</div>
          <span class="type-tag ${isLand ? 'land' : 'roof'}">${isLand ? 'Arazi GES' : 'Çatı GES'}</span>
        </td>
        <td>
          <strong>${p.system_kwp.toLocaleString('tr-TR', { minimumFractionDigits: 2 })} kWp DC</strong>
          <div style="font-size:0.74rem;color:#64748B;">${p.panel_count.toLocaleString('tr-TR')}×${p.panel_watt_p}W${trTxt}</div>
        </td>
        <td>
          <strong>$${Math.round(p.capex_usd).toLocaleString('tr-TR')}</strong>
          ${discHtml}
          <div style="font-size:0.73rem;color:#64748B;">ROI: ${p.payback_years} Yıl</div>
        </td>
        <td>
          <strong>${p.owner_name}</strong>
          <div style="font-size:0.71rem;color:#64748B;">${p.owner_role_label}</div>
        </td>
        <td>${selectHtml}</td>
        <td>
          <div class="row-actions">
            <button type="button" class="act-btn chat-btn ${isPending ? 'pending' : ''} btn-chat-proj" data-pid="${p.id}" title="Proje İçi Mesajlaşma &amp; Admin Onayı">
              💬 ${isPending && isAdmin ? 'Onayla' : 'Mesaj'} (${msgCnt})
            </button>
            <a class="act-btn studio" href="/studio.html?project_id=${p.id}">3D Aç →</a>
            <button type="button" class="act-btn btn-print-proj" data-pid="${p.id}" title="Yazdırılabilir Teklif Özeti">🖨</button>
            <button type="button" class="act-btn btn-edit-proj" data-pid="${p.id}">Detay</button>
            <button type="button" class="act-btn danger btn-del-proj" data-pid="${p.id}">✕</button>
          </div>
        </td>
      `;
      tbody.appendChild(tr);
    });

    tbody.querySelectorAll('.status-select').forEach((sel) => {
      sel.addEventListener('change', async () => {
        const pid = parseInt(sel.dataset.pid, 10);
        try {
          await apiFetch(`/api/projects/${pid}`, {
            method: 'PATCH',
            body: JSON.stringify({ status: sel.value }),
          });
          showToast('Teklif durumu güncellendi');
          refreshDashboardAndProjects();
        } catch (err) {
          alert(err.message);
          loadProjectsList();
        }
      });
    });

    tbody.querySelectorAll('.btn-chat-proj').forEach((btn) => {
      btn.addEventListener('click', () => {
        const found = state.projects.find((x) => x.id === parseInt(btn.dataset.pid, 10));
        if (found) openProjectChatModal(found);
      });
    });

    tbody.querySelectorAll('.btn-edit-proj').forEach((btn) => {
      btn.addEventListener('click', () => {
        const found = state.projects.find((x) => x.id === parseInt(btn.dataset.pid, 10));
        if (found) openProjectEditModal(found);
      });
    });

    tbody.querySelectorAll('.btn-print-proj').forEach((btn) => {
      btn.addEventListener('click', () => {
        const found = state.projects.find((x) => x.id === parseInt(btn.dataset.pid, 10));
        if (found) printExecutiveQuote(found);
      });
    });

    tbody.querySelectorAll('.btn-del-proj').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const pid = parseInt(btn.dataset.pid, 10);
        if (!confirm('Bu projeyi CRM arşivinden silmek istediğinize emin misiniz?')) return;
        try {
          await apiFetch(`/api/projects/${pid}`, { method: 'DELETE' });
          showToast('Proje silindi');
          refreshDashboardAndProjects();
        } catch (err) {
          alert(err.message);
        }
      });
    });
  }

  function openProjectEditModal(p) {
    state.editingProject = p;
    $('editProjId').value = String(p.id);
    $('editProjTitle').value = p.title;
    const isAdmin = state.user && state.user.role === 'admin';
    const approvedOpt = $('editProjStatus').querySelector('option[value="approved"]');
    if (approvedOpt) {
      approvedOpt.disabled = !isAdmin && p.status !== 'approved';
    }
    $('editProjStatus').value = p.status;
    $('editProjDiscount').value = p.discount_pct || 0;
    $('editProjNotes').value = p.notes || '';
    $('editOpenInStudioBtn').href = `/studio.html?project_id=${p.id}`;

    const maxD = state.settings ? state.settings.sales_max_discount_pct : 8;
    $('editDiscountHint').textContent = state.user.role === 'sales'
      ? `Satış indirim yetki limitiniz: %${maxD}`
      : 'Admin / Mühendis özel iskonto tanımlayabilir';

    const updatePreview = () => {
      const d = Math.max(0, Math.min(40, parseFloat($('editProjDiscount').value) || 0));
      const base = p.base_capex_usd || p.capex_usd;
      const net = Math.round(base * (1 - d / 100));
      $('editPricePreview').textContent = `$${net.toLocaleString('tr-TR')}`;
    };
    $('editProjDiscount').oninput = updatePreview;
    updatePreview();

    const rs = p.result_summary || {};
    $('editProjSummaryBox').innerHTML = `
      <strong>${p.project_code} Teknik Özet:</strong><br/>
      • Saha: ${Math.round(p.gross_area_m2).toLocaleString('tr-TR')} m² • ${p.panel_count.toLocaleString('tr-TR')} × ${p.panel_watt_p}Wp (${p.system_kwp} kWp)<br/>
      • İnvertör: ${rs.inverter_summary || `${p.inverter_kw_ac} kW AC`}<br/>
      • Trafo: ${rs.transformer_summary || (p.transformer_kva ? `${p.transformer_kva} kVA` : 'AG Bağlantı')}
    `;
    $('projectEditDialog').showModal();
  }

  // ── Project Internal Messaging & Admin Approval Modal ────────────────
  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function updateChatModalHeader(p) {
    $('chatDialogTitle').textContent = `${p.project_code} — Proje İçi Mesajlaşma & Onay`;
    $('chatProjMeta').textContent = `${p.customer_name} (${p.city}) • ${p.system_kwp} kWp • $${Math.round(p.capex_usd).toLocaleString('tr-TR')}`;
    const badge = $('chatProjStatusBadge');
    badge.textContent = p.status_label || p.status;
    badge.classList.toggle('approved', p.status === 'approved');

    const isAdmin = state.user && state.user.role === 'admin';
    $('btnRequestAdminApproval').classList.toggle('hidden', isAdmin || p.status === 'approved');
    $('btnAdminApproveProj').classList.toggle('hidden', !isAdmin);
    $('btnAdminRequestRevision').classList.toggle('hidden', !isAdmin);
  }

  function renderProjectChatThread(items) {
    const box = $('chatThreadBox');
    if (!items || !items.length) {
      box.innerHTML = '<div style="text-align:center;color:#64748B;font-size:0.8rem;padding:2rem 1rem;">Henüz bu proje için mesaj yazılmadı. İlk notu aşağıdan ekleyebilirsiniz.</div>';
      return;
    }
    box.innerHTML = items
      .map((m) => {
        const isMine = state.user && m.user_id === state.user.id;
        const decTag = m.decision_tag || '';
        const decHtml = m.decision_label
          ? `<div class="pm-decision ${escapeHtml(decTag)}">${escapeHtml(m.decision_label)}</div>`
          : '';
        return `
          <div class="pm-bubble role-${escapeHtml(m.sender_role)} ${isMine ? 'mine' : ''}">
            <div class="pm-meta">
              <strong>${escapeHtml(m.sender_name)} <span style="font-weight:500;color:#64748B;">(${escapeHtml(m.sender_role_label)})</span></strong>
              <span>${escapeHtml((m.created_at || '').slice(0, 16))}</span>
            </div>
            <div class="pm-text">${escapeHtml(m.message)}</div>
            ${decHtml}
          </div>
        `;
      })
      .join('');
    box.scrollTop = box.scrollHeight;
  }

  async function openProjectChatModal(p) {
    state.chatProject = p;
    window.__solarAgentContext = p;
    updateChatModalHeader(p);
    $('inpProjectChatMsg').value = '';
    $('chatThreadBox').innerHTML = '<div style="padding:1.5rem;text-align:center;color:#64748B;font-size:0.8rem;">Mesajlar yükleniyor...</div>';
    $('projectChatDialog').showModal();
    try {
      const data = await apiFetch(`/api/projects/${p.id}/messages`);
      if (data.project) {
        state.chatProject = data.project;
        updateChatModalHeader(data.project);
      }
      renderProjectChatThread(data.items || []);
    } catch (err) {
      $('chatThreadBox').innerHTML = `<div style="padding:1rem;color:#B91C1C;">${escapeHtml(err.message)}</div>`;
    }
  }

  async function submitProjectChatAction(decision = '') {
    if (!state.chatProject) return;
    const msg = $('inpProjectChatMsg').value.trim();
    if (!msg && !decision) {
      $('inpProjectChatMsg').focus();
      return;
    }
    try {
      const res = await apiFetch(`/api/projects/${state.chatProject.id}/messages`, {
        method: 'POST',
        body: JSON.stringify({ message: msg, decision }),
      });
      $('inpProjectChatMsg').value = '';
      if (res.project) {
        state.chatProject = res.project;
        updateChatModalHeader(res.project);
      }
      renderProjectChatThread(res.items || []);
      if (decision === 'request_approval') showToast('Proje Admin onayına gönderildi');
      else if (decision === 'approve') showToast('Teklif resmi olarak onaylandı ✓');
      else if (decision === 'revision') showToast('Ekibe revizyon talebi iletildi');
      else showToast('Mesaj gönderildi');
      refreshDashboardAndProjects();
    } catch (err) {
      alert(err.message);
    }
  }

  // ── Team & Audit Management (Admin) ──────────────────────────────────
  async function refreshUsers() {
    try {
      const data = await apiFetch('/api/admin/users');
      const tbody = $('usersTableBody');
      tbody.innerHTML = '';
      (data.items || []).forEach((u) => {
        const tr = document.createElement('tr');
        const isSelf = state.user && u.id === state.user.id;
        tr.innerHTML = `
          <td>
            <strong>${u.full_name}</strong>
            <div style="font-size:0.74rem;color:#64748B;">${u.title}</div>
          </td>
          <td style="font-family:var(--font-mono);font-size:0.76rem;">${u.email}</td>
          <td>
            <select class="status-select user-role-sel" data-uid="${u.id}" ${isSelf ? 'disabled' : ''}>
              <option value="admin" ${u.role === 'admin' ? 'selected' : ''}>Admin</option>
              <option value="engineer" ${u.role === 'engineer' ? 'selected' : ''}>Mühendis</option>
              <option value="sales" ${u.role === 'sales' ? 'selected' : ''}>Satıcı (Satış)</option>
            </select>
          </td>
          <td>
            <span class="type-tag ${u.is_active ? 'land' : 'roof'}">${u.is_active ? 'Aktif' : 'Pasif'}</span>
          </td>
          <td>
            ${isSelf ? '<small style="color:#64748B;">Aktif Oturum</small>' : `
              <div class="row-actions">
                <button type="button" class="act-btn btn-reset-pw" data-uid="${u.id}" data-name="${u.full_name}">Şifre Sıfırla</button>
                <button type="button" class="act-btn btn-toggle-user" data-uid="${u.id}" data-active="${u.is_active ? '1' : '0'}">
                  ${u.is_active ? 'Pasife Al' : 'Aktifleştir'}
                </button>
                <button type="button" class="act-btn danger btn-del-user" data-uid="${u.id}" data-name="${u.full_name}">Sil</button>
              </div>
            `}
          </td>
        `;
        tbody.appendChild(tr);
      });

      tbody.querySelectorAll('.user-role-sel').forEach((sel) => {
        sel.addEventListener('change', async () => {
          try {
            await apiFetch(`/api/admin/users/${sel.dataset.uid}`, {
              method: 'PATCH',
              body: JSON.stringify({ role: sel.value }),
            });
            showToast('Kullanıcı yetki rolü güncellendi');
            refreshUsers();
          } catch (err) {
            alert(err.message);
            refreshUsers();
          }
        });
      });

      tbody.querySelectorAll('.btn-toggle-user').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const currentlyActive = btn.dataset.active === '1';
          try {
            await apiFetch(`/api/admin/users/${btn.dataset.uid}`, {
              method: 'PATCH',
              body: JSON.stringify({ is_active: !currentlyActive }),
            });
            showToast('Kullanıcı durumu güncellendi');
            refreshUsers();
            refreshDashboardAndProjects();
          } catch (err) {
            alert(err.message);
          }
        });
      });

      tbody.querySelectorAll('.btn-reset-pw').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const newPw = prompt(`${btn.dataset.name} için yeni şifre girin (en az 6 karakter):`);
          if (!newPw) return;
          try {
            await apiFetch(`/api/admin/users/${btn.dataset.uid}`, {
              method: 'PATCH',
              body: JSON.stringify({ new_password: newPw }),
            });
            showToast(`${btn.dataset.name} şifresi güncellendi`);
          } catch (err) {
            alert(err.message);
          }
        });
      });

      tbody.querySelectorAll('.btn-del-user').forEach((btn) => {
        btn.addEventListener('click', async () => {
          if (!confirm(`${btn.dataset.name} kullanıcısını kalıcı olarak silmek istediğinize emin misiniz? (Kaydettiği projeler korunur.)`)) return;
          try {
            await apiFetch(`/api/admin/users/${btn.dataset.uid}`, { method: 'DELETE' });
            showToast(`${btn.dataset.name} silindi`);
            refreshUsers();
            refreshDashboardAndProjects();
          } catch (err) {
            alert(err.message);
          }
        });
      });
    } catch (err) {
      showToast(err.message);
    }
  }

  function renderAuditLogs(logs) {
    const tbody = $('auditTableBody');
    if (!tbody) return;
    tbody.innerHTML = logs
      .map(
        (l) => `<tr>
          <td style="font-family:var(--font-mono);font-size:0.73rem;color:#64748B;">${l.created_at}</td>
          <td><strong>${l.user_name}</strong></td>
          <td><span class="code-pill">${l.role}</span></td>
          <td style="font-family:var(--font-mono);font-size:0.73rem;font-weight:700;">${l.action}</td>
          <td>${l.detail}</td>
        </tr>`
      )
      .join('');
  }

  function printExecutiveQuote(p) {
    const s = state.settings || {};
    const rs = p.result_summary || {};
    const bomRows = (rs.bom_summary || [])
      .map((r) => `<tr><td>${r.item}</td><td>${r.spec}</td><td style="text-align:right;font-weight:700;">${r.qty}</td></tr>`)
      .join('');
    const logoHtml = s.has_logo
      ? `<img src="/api/company-logo?t=${Date.now()}" style="max-height:54px;max-width:180px;object-fit:contain;" alt="Logo" />`
      : `<div style="font-size:18px;font-weight:800;color:#0A1A36;">${s.company_name || 'SolarAgent Mühendislik A.Ş.'}</div>`;

    const win = window.open('', '_blank', 'width=880,height=920');
    if (!win) return;
    win.document.write(`<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8"/>
      <title>${p.project_code} — ${p.title}</title>
      <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; color:#0F172A; margin:34px; line-height:1.5; }
        .hdr { display:flex; justify-content:space-between; align-items:center; border-bottom:2px solid #0A1A36; padding-bottom:14px; margin-bottom:18px; }
        .grid { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin:16px 0; }
        .box { border:1px solid #CBD5E1; border-radius:8px; padding:10px 12px; background:#F8FAFC; }
        .box span { display:block; font-size:11px; color:#64748B; text-transform:uppercase; font-weight:700; }
        .box strong { font-size:17px; color:#0A1A36; }
        table { width:100%; border-collapse:collapse; margin-top:12px; font-size:13px; }
        th, td { border:1px solid #CBD5E1; padding:7px 10px; text-align:left; }
        th { background:#0A1A36; color:#FFFFFF; font-size:12px; }
        .foot { margin-top:22px; font-size:11.5px; color:#475569; border-top:1px solid #E2E8F0; padding-top:10px; }
        @media print { .no-print { display:none; } }
      </style></head><body>
      <div class="no-print" style="text-align:right;margin-bottom:12px;">
        <button onclick="window.print()" style="padding:8px 16px;background:#0A1A36;color:#FFB020;border:none;border-radius:6px;font-weight:700;cursor:pointer;">PDF Kaydet / Yazdır 🖨</button>
      </div>
      <div class="hdr">
        <div>
          <div style="font-size:12px;font-weight:700;color:#1D4ED8;">KURUMSAL GES ÖN FİZİBİLİTE &amp; YATIRIM TEKLİFİ • ${p.project_code}</div>
          <h2 style="margin:4px 0 2px;">${p.title}</h2>
          <div style="font-size:13px;color:#475569;">Müşteri: <strong>${p.customer_name}</strong> (${p.city}${p.parcel_label ? ' • ' + p.parcel_label : ''}) | Durum: ${p.status_label}</div>
        </div>
        <div>${logoHtml}</div>
      </div>
      <div class="grid">
        <div class="box"><span>Kurulu Güç (DC / AC)</span><strong>${p.system_kwp.toLocaleString('tr-TR')} kWp / ${Math.round(p.inverter_kw_ac).toLocaleString('tr-TR')} kW</strong></div>
        <div class="box"><span>Net Yatırım Teklifi ${p.discount_pct > 0 ? `(-%${p.discount_pct})` : ''}</span><strong>$${Math.round(p.capex_usd).toLocaleString('tr-TR')} (~${Math.round(p.capex_tl).toLocaleString('tr-TR')} TL)</strong></div>
        <div class="box"><span>Amortisman &amp; Yıllık Üretim</span><strong>${p.payback_years} Yıl • ${Math.round(p.annual_production_kwh).toLocaleString('tr-TR')} kWh</strong></div>
      </div>
      <p style="font-size:13px;"><strong>Teknik Özet:</strong> ${p.panel_count.toLocaleString('tr-TR')} × ${p.panel_watt_p} Wp PV panel • İnvertör: ${rs.inverter_summary || '—'} • Trafo: ${rs.transformer_summary || 'AG Bağlantı'}</p>
      ${p.notes ? `<p style="font-size:13px;background:#FFFBEB;border:1px solid #FDE68A;padding:8px 12px;border-radius:6px;"><strong>Proje Notu:</strong> ${p.notes}</p>` : ''}
      ${bomRows ? `<h4 style="margin:16px 0 6px;">Malzeme ve Ekipman Özeti (BoM)</h4><table><thead><tr><th>Kalem</th><th>Özellik</th><th style="text-align:right;">Miktar</th></tr></thead><tbody>${bomRows}</tbody></table>` : ''}
      <div class="foot">
        <strong>${s.company_name || 'SolarAgent Mühendislik A.Ş.'}</strong> • ${s.contact_phone || ''} • ${s.contact_email || ''} • Hesaplama Kuru: 1$ = ${s.usd_try_rate || 34.5} TL (%0.5/yıl panel yaşlanması dikkate alınmıştır).
      </div>
      </body></html>`);
    win.document.close();
  }

  function exportProjectsCsv() {
    if (!state.projects.length) {
      showToast('Dışa aktarılacak proje bulunamadı');
      return;
    }
    const headers = [
      'Proje Kodu', 'Başlık', 'Müşteri', 'Şehir', 'Parsel', 'Tip',
      'Panel Adedi', 'Panel Wp', 'Kurulu Güç (kWp)', 'İnvertör (kW AC)',
      'Trafo (kVA)', 'İndirim (%)', 'Net Teklif ($)', 'Net Teklif (TL)',
      'Amortisman (Yıl)', 'Durum', 'Sorumlu', 'Son Güncelleme',
    ];
    const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const lines = [headers.map(esc).join(';')];
    state.projects.forEach((p) => {
      lines.push([
        p.project_code,
        p.title,
        p.customer_name,
        p.city,
        p.parcel_label,
        p.installation_type === 'land_parcel' ? 'Arazi GES' : 'Çatı GES',
        p.panel_count,
        p.panel_watt_p,
        p.system_kwp,
        p.inverter_kw_ac,
        p.transformer_kva,
        p.discount_pct,
        Math.round(p.capex_usd),
        Math.round(p.capex_tl),
        p.payback_years,
        p.status_label,
        p.owner_name,
        p.updated_at,
      ].map(esc).join(';'));
    });
    // UTF-8 BOM + semicolon delimiter opens cleanly in Turkish Excel on macOS & Windows
    const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `solaragent_crm_projeler_${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('CRM proje listesi Excel (.csv) olarak indirildi');
  }

  // ── Boot & Event Listeners ───────────────────────────────────────────
  async function boot() {
    $('loginForm').addEventListener('submit', (e) => {
      e.preventDefault();
      performLogin($('inpLoginEmail').value.trim(), $('inpLoginPassword').value);
    });

    document.querySelectorAll('.qd-role-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        $('inpLoginEmail').value = btn.dataset.email;
        $('inpLoginPassword').value = btn.dataset.pw;
        performLogin(btn.dataset.email, btn.dataset.pw);
      });
    });

    $('btnLogout').addEventListener('click', performLogout);
    if ($('btnExportCsv')) {
      $('btnExportCsv').addEventListener('click', exportProjectsCsv);
    }
    if ($('btnPrintProjectQuote')) {
      $('btnPrintProjectQuote').addEventListener('click', () => {
        if (state.editingProject) printExecutiveQuote(state.editingProject);
      });
    }
    if ($('inpLogoFile')) {
      $('inpLogoFile').addEventListener('change', async (e) => {
        const file = e.target.files && e.target.files[0];
        if (!file) return;
        const fd = new FormData();
        fd.append('file', file);
        try {
          const headers = state.token ? { Authorization: `Bearer ${state.token}` } : {};
          const r = await fetch('/api/admin/logo', { method: 'POST', headers, body: fd });
          const d = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(d.detail || 'Logo yüklenemedi');
          showToast('Kurumsal logo yüklendi — PDF tekliflere otomatik basılacak');
          refreshDashboardAndProjects();
        } catch (err) {
          alert(err.message);
        } finally {
          e.target.value = '';
        }
      });
    }
    if ($('btnRemoveLogo')) {
      $('btnRemoveLogo').addEventListener('click', async () => {
        try {
          await apiFetch('/api/admin/logo', { method: 'DELETE' });
          showToast('Özel logo kaldırıldı');
          refreshDashboardAndProjects();
        } catch (err) {
          alert(err.message);
        }
      });
    }

    document.querySelectorAll('#portalNav .ps-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchTab(btn.dataset.ptab));
    });

    document.querySelectorAll('#statusFilterGroup .sf-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('#statusFilterGroup .sf-pill').forEach((b) => b.classList.toggle('active', b === btn));
        state.statusFilter = btn.dataset.status;
        loadProjectsList();
      });
    });

    let searchTimer = null;
    $('inpProjectSearch').addEventListener('input', (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.searchQuery = e.target.value.trim();
        loadProjectsList();
      }, 220);
    });

    $('pricingForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await apiFetch('/api/admin/settings', {
          method: 'PUT',
          body: JSON.stringify({
            company_name: $('setCompanyName').value.trim(),
            usd_try_rate: parseFloat($('setUsdTry').value),
            sales_max_discount_pct: parseFloat($('setMaxDiscount').value),
            enabled_panel_watts: $('setEnabledWatts').value.trim(),
            contact_phone: $('setPhone').value.trim(),
            contact_email: $('setEmail').value.trim(),
            tier_land_small_usd: parseFloat($('setLandSmall').value),
            tier_land_500kw_usd: parseFloat($('setLand500kw').value),
            tier_land_2mw_usd: parseFloat($('setLand2mw').value),
            tier_land_5mw_usd: parseFloat($('setLand5mw').value),
            tier_roof_small_usd: parseFloat($('setRoofSmall').value),
            tier_roof_250kw_usd: parseFloat($('setRoof250kw').value),
            tier_roof_1mw_usd: parseFloat($('setRoof1mw').value),
          }),
        });
        showToast('Şirket birim fiyatları ve kur güncellendi');
        refreshDashboardAndProjects();
      } catch (err) {
        alert(err.message);
      }
    });

    $('createUserForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await apiFetch('/api/admin/users', {
          method: 'POST',
          body: JSON.stringify({
            full_name: $('nuName').value.trim(),
            email: $('nuEmail').value.trim(),
            password: $('nuPassword').value,
            role: $('nuRole').value,
            title: $('nuTitle').value.trim(),
          }),
        });
        $('createUserForm').reset();
        showToast('Yeni ekip üyesi oluşturuldu');
        refreshUsers();
        refreshDashboardAndProjects();
      } catch (err) {
        alert(err.message);
      }
    });

    $('btnCloseProjDialog').addEventListener('click', () => $('projectEditDialog').close());
    if ($('btnCloseChatDialog')) {
      $('btnCloseChatDialog').addEventListener('click', () => $('projectChatDialog').close());
    }
    if ($('projectChatForm')) {
      $('projectChatForm').addEventListener('submit', (e) => {
        e.preventDefault();
        submitProjectChatAction('');
      });
    }
    if ($('btnRequestAdminApproval')) {
      $('btnRequestAdminApproval').addEventListener('click', () => submitProjectChatAction('request_approval'));
    }
    if ($('btnAdminApproveProj')) {
      $('btnAdminApproveProj').addEventListener('click', () => submitProjectChatAction('approve'));
    }
    if ($('btnAdminRequestRevision')) {
      $('btnAdminRequestRevision').addEventListener('click', () => submitProjectChatAction('revision'));
    }
    $('projectEditForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const pid = parseInt($('editProjId').value, 10);
      try {
        await apiFetch(`/api/projects/${pid}`, {
          method: 'PATCH',
          body: JSON.stringify({
            title: $('editProjTitle').value.trim(),
            status: $('editProjStatus').value,
            discount_pct: parseFloat($('editProjDiscount').value) || 0,
            notes: $('editProjNotes').value.trim(),
          }),
        });
        $('projectEditDialog').close();
        showToast('Proje bilgileri kaydedildi');
        refreshDashboardAndProjects();
      } catch (err) {
        alert(err.message);
      }
    });

    // Auto-resume active session if logged in via localStorage token or cookie
    try {
      const me = await apiFetch('/api/auth/me');
      if (me.authenticated && me.user) {
        state.user = me.user;
        state.settings = me.company_settings;
        enterPortal();
      }
    } catch {
      // Guest view stays on login screen
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
