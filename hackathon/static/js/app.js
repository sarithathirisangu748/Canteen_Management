let currentRole = null;
let currentUser = null;
let studentData = null;
let cart = {}; // { itemId: quantity }
let activeCategory = "All";

document.addEventListener("DOMContentLoaded", checkSession);

function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 2800);
}

async function api(url, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

async function checkSession() {
  try {
    const data = await api("/api/auth/me");
    if (data.authenticated) {
      currentRole = data.role;
      currentUser = data.user;
      renderApp();
    } else {
      showAuthView();
    }
  } catch {
    showAuthView();
  }
}

function showAuthView() {
  document.getElementById("authView").classList.remove("hidden");
  document.getElementById("studentView").classList.add("hidden");
  document.getElementById("adminView").classList.add("hidden");
  document.getElementById("logoutBtn").classList.add("hidden");
  document.getElementById("userBadge").classList.add("hidden");
}

function renderApp() {
  document.getElementById("authView").classList.add("hidden");
  document.getElementById("logoutBtn").classList.remove("hidden");
  const badge = document.getElementById("userBadge");
  badge.classList.remove("hidden");

  if (currentRole === "student") {
    badge.textContent = `🎓 ${currentUser.name}`;
    document.getElementById("studentView").classList.remove("hidden");
    document.getElementById("adminView").classList.add("hidden");
    loadStudentDashboard();
  } else if (currentRole === "admin") {
    badge.textContent = `🛡️ ${currentUser.name}`;
    document.getElementById("adminView").classList.remove("hidden");
    document.getElementById("studentView").classList.add("hidden");
    loadAdminDashboard();
  }
}

// -------------------- AUTH --------------------
function switchAuthTab(tab) {
  document.getElementById("tabStudent").classList.toggle("active", tab === "student");
  document.getElementById("tabAdmin").classList.toggle("active", tab === "admin");
  document.getElementById("studentAuthPanel").classList.toggle("hidden", tab !== "student");
  document.getElementById("adminAuthPanel").classList.toggle("hidden", tab !== "admin");
}

function toggleStudentMode(mode) {
  document.getElementById("btnShowLogin").classList.toggle("active", mode === "login");
  document.getElementById("btnShowRegister").classList.toggle("active", mode === "register");
  document.getElementById("studentLoginForm").classList.toggle("hidden", mode !== "login");
  document.getElementById("studentRegisterForm").classList.toggle("hidden", mode !== "register");
}

async function handleStudentLogin(e) {
  e.preventDefault();
  try {
    const res = await api("/api/auth/student/login", "POST", {
      roll_no: document.getElementById("stuLoginRoll").value,
      password: document.getElementById("stuLoginPass").value,
    });
    currentRole = "student";
    currentUser = res.user;
    showToast(res.message);
    renderApp();
  } catch (err) {
    showToast(err.message);
  }
}

async function handleStudentRegister(e) {
  e.preventDefault();
  try {
    const res = await api("/api/auth/student/register", "POST", {
      roll_no: document.getElementById("stuRegRoll").value,
      name: document.getElementById("stuRegName").value,
      email: document.getElementById("stuRegEmail").value,
      password: document.getElementById("stuRegPass").value,
    });
    showToast(res.message);
    checkSession();
  } catch (err) {
    showToast(err.message);
  }
}

async function handleAdminLogin(e) {
  e.preventDefault();
  try {
    const res = await api("/api/auth/admin/login", "POST", {
      username: document.getElementById("adminUser").value,
      password: document.getElementById("adminPass").value,
    });
    currentRole = "admin";
    currentUser = res.user;
    showToast(res.message);
    renderApp();
  } catch (err) {
    showToast(err.message);
  }
}

async function logout() {
  await api("/api/auth/logout", "POST");
  currentRole = null;
  currentUser = null;
  cart = {};
  showAuthView();
  showToast("Logged out 🌸");
}

// -------------------- STUDENT DASHBOARD --------------------
async function loadStudentDashboard() {
  try {
    studentData = await api("/api/student/dashboard");
    const s = studentData.student;
    document.getElementById("stuName").textContent = s.name;
    document.getElementById("stuRoll").textContent = `${s.roll_no} • ${s.email}`;
    document.getElementById("stuBalance").textContent = `₹${s.balance.toFixed(2)}`;
    document.getElementById("stuSeatsCount").textContent = `${studentData.available_seats_count} / ${studentData.total_seats_count}`;

    renderCategories();
    renderMenu();
    renderSeats();
    renderStudentOrders();
    updateCartBar();
  } catch (err) {
    showToast(err.message);
  }
}

function showStudentTab(tab, btn) {
  document.querySelectorAll("#studentView .nav-item").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById("stuSectionMenu").classList.toggle("hidden", tab !== "menu");
  document.getElementById("stuSectionSeats").classList.toggle("hidden", tab !== "seats");
  document.getElementById("stuSectionOrders").classList.toggle("hidden", tab !== "orders");
}

function renderCategories() {
  const cats = ["All", ...new Set(studentData.menu.map((m) => m.category))];
  const el = document.getElementById("categoryPills");
  el.innerHTML = cats
    .map(
      (c) =>
        `<button class="cat-pill ${c === activeCategory ? "active" : ""}" onclick="setCategory('${c}')">${c}</button>`
    )
    .join("");
}

function setCategory(cat) {
  activeCategory = cat;
  renderCategories();
  renderMenu();
}

function renderMenu() {
  const items =
    activeCategory === "All"
      ? studentData.menu
      : studentData.menu.filter((m) => m.category === activeCategory);

  const grid = document.getElementById("menuGrid");
  grid.innerHTML = items
    .map((m) => {
      const qty = cart[m.id] || 0;
      const out = !m.available || m.stock <= 0;
      return `
      <div class="food-card">
        <div>
          <div class="food-top">
            <span class="food-emoji">${m.emoji}</span>
            <span class="stock-tag ${out ? "out" : ""}">${out ? "Out of stock" : `${m.stock} left`}</span>
          </div>
          <h4>${m.name}</h4>
          <p class="food-desc">${m.description || m.category}</p>
        </div>
        <div class="food-bottom">
          <span class="price">₹${m.price.toFixed(0)}</span>
          <div class="qty-ctrl">
            <button class="qty-btn" onclick="changeQty(${m.id}, -1)" ${qty === 0 ? "disabled" : ""}>−</button>
            <strong>${qty}</strong>
            <button class="qty-btn" onclick="changeQty(${m.id}, 1, ${m.stock})" ${out || qty >= m.stock ? "disabled" : ""}>+</button>
          </div>
        </div>
      </div>`;
    })
    .join("");
}

function changeQty(id, delta, maxStock = 99) {
  const next = (cart[id] || 0) + delta;
  if (next <= 0) delete cart[id];
  else if (next <= maxStock) cart[id] = next;
  renderMenu();
  updateCartBar();
}

function updateCartBar() {
  const bar = document.getElementById("cartBar");
  let count = 0;
  let total = 0;
  for (const [id, qty] of Object.entries(cart)) {
    const item = studentData.menu.find((m) => m.id === Number(id));
    if (item) {
      count += qty;
      total += item.price * qty;
    }
  }
  if (count === 0) {
    bar.classList.add("hidden");
  } else {
    bar.classList.remove("hidden");
    document.getElementById("cartCount").textContent = `${count} item${count > 1 ? "s" : ""}`;
    document.getElementById("cartTotal").textContent = `Total: ₹${total.toFixed(2)}`;
  }
}

async function placeOrder() {
  const items = Object.entries(cart).map(([id, quantity]) => ({ id: Number(id), quantity }));
  try {
    const res = await api("/api/orders", "POST", { items });
    cart = {};
    showToast(`${res.message} (₹${res.total_amount.toFixed(2)})`);
    loadStudentDashboard();
  } catch (err) {
    showToast(err.message);
  }
}

function renderSeats() {
  const myId = studentData.student.id;
  const map = document.getElementById("seatMap");
  map.innerHTML = studentData.seats
    .map((s) => {
      const isMine = s.is_occupied && s.occupied_by_student_id === myId;
      const isTaken = s.is_occupied && !isMine;
      const cls = isMine ? "mine" : isTaken ? "taken" : "";
      return `
      <button class="seat-btn ${cls}" ${isTaken ? "disabled" : ""} onclick="toggleSeat(${s.id})">
        🪑 ${s.seat_number}
        <small>${isMine ? "Yours (tap to free)" : isTaken ? "Occupied" : s.zone}</small>
      </button>`;
    })
    .join("");
}

async function toggleSeat(seatId) {
  try {
    const res = await api("/api/seats/book", "POST", { seat_id: seatId });
    showToast(res.message);
    loadStudentDashboard();
  } catch (err) {
    showToast(err.message);
  }
}

function renderStudentOrders() {
  const el = document.getElementById("ordersList");
  if (!studentData.orders.length) {
    el.innerHTML = `<div class="order-card">No purchases yet. Order something yummy! 🧁</div>`;
    return;
  }
  el.innerHTML = studentData.orders
    .map((o) => {
      const itemsStr = o.items.map((i) => `${i.emoji} ${i.name} ×${i.quantity}`).join(", ");
      return `
      <div class="order-card">
        <div>
          <strong>Order #${o.id}</strong> • <small>${o.created_at}</small>
          <div>${itemsStr}</div>
        </div>
        <strong class="price">₹${o.total_amount.toFixed(2)}</strong>
      </div>`;
    })
    .join("");
}

// -------------------- ADMIN DASHBOARD --------------------
async function loadAdminDashboard() {
  try {
    const data = await api("/api/admin/dashboard");
    document.getElementById("admVisitors").textContent = data.stats.total_visitors;
    document.getElementById("admTodayVisitors").textContent = `${data.stats.today_visitors} visited today`;
    document.getElementById("admRevenue").textContent = `₹${data.stats.total_revenue.toFixed(0)}`;
    document.getElementById("admOrdersCount").textContent = `${data.stats.total_orders} total orders`;
    document.getElementById("admSeats").textContent = `${data.stats.available_seats} / ${data.stats.total_seats}`;

    document.getElementById("adminStockList").innerHTML = data.menu
      .map(
        (m) => `
      <div class="stock-row">
        <div>
          <strong>${m.emoji} ${m.name}</strong> <small>(${m.category} • ₹${m.price})</small>
          <div>Available Stack: <b>${m.stock}</b></div>
        </div>
        <div class="qty-ctrl">
          <button class="btn-mini" onclick="updateStock(${m.id}, 5)">+5 Stack</button>
          <button class="btn-mini" onclick="updateStock(${m.id}, 15)">+15 Stack</button>
          <button class="btn-mini" onclick="updateStock(${m.id}, -5)">-5</button>
        </div>
      </div>`
      )
      .join("");

    document.getElementById("adminStudentsList").innerHTML = data.students
      .map(
        (s) => `
      <div class="stock-row">
        <div>
          <strong>${s.name}</strong> <small>(${s.roll_no})</small>
          <div>Balance: <b>₹${s.balance.toFixed(2)}</b></div>
        </div>
        <div class="qty-ctrl">
          <button class="btn-mini" onclick="topupStudent(${s.id}, 100)">+₹100</button>
          <button class="btn-mini" onclick="topupStudent(${s.id}, 500)">+₹500</button>
        </div>
      </div>`
      )
      .join("");

    document.getElementById("adminOrdersList").innerHTML = data.recent_orders
      .map(
        (o) => `
      <div class="order-card">
        <div>
          <strong>#${o.id} • ${o.student_name} (${o.roll_no})</strong>
          <div><small>${o.created_at}</small></div>
        </div>
        <strong class="price">₹${o.total_amount.toFixed(2)}</strong>
      </div>`
      )
      .join("");
  } catch (err) {
    showToast(err.message);
  }
}

function showAdminTab(tab, btn) {
  document.querySelectorAll("#adminView .nav-item").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById("admSectionStock").classList.toggle("hidden", tab !== "stock");
  document.getElementById("admSectionStudents").classList.toggle("hidden", tab !== "students");
  document.getElementById("admSectionOrders").classList.toggle("hidden", tab !== "orders");
}

async function updateStock(itemId, addStock) {
  try {
    const res = await api("/api/admin/stock", "POST", { item_id: itemId, add_stock: addStock });
    showToast(res.message);
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message);
  }
}

async function adminAddItem(e) {
  e.preventDefault();
  try {
    const res = await api("/api/admin/stock", "POST", {
      action: "add_item",
      name: document.getElementById("newItemName").value,
      category: document.getElementById("newItemCat").value,
      price: document.getElementById("newItemPrice").value,
      stock: document.getElementById("newItemStock").value,
      emoji: document.getElementById("newItemEmoji").value || "🍽️",
    });
    e.target.reset();
    showToast(res.message);
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message);
  }
}

async function topupStudent(studentId, amount) {
  try {
    const res = await api("/api/admin/students/topup", "POST", { student_id: studentId, amount });
    showToast(res.message);
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message);
  }
}

async function resetSeats() {
  try {
    const res = await api("/api/admin/seats/reset", "POST");
    showToast(res.message);
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message);
  }
}

// -------------------- FOODIE CHATBOT --------------------
function toggleFoodie() {
  document.getElementById("foodieWindow").classList.toggle("hidden");
}

function askFoodieChip(text) {
  document.getElementById("foodieInput").value = text;
  sendFoodieMessage(new Event("submit"));
}

async function sendFoodieMessage(e) {
  e.preventDefault();
  const input = document.getElementById("foodieInput");
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";

  const box = document.getElementById("foodieMessages");
  box.innerHTML += `<div class="user-msg">${msg}</div>`;
  box.scrollTop = box.scrollHeight;

  try {
    const res = await api("/api/chatbot", "POST", { message: msg });
    box.innerHTML += `<div class="bot-msg">${res.reply}</div>`;
  } catch {
    box.innerHTML += `<div class="bot-msg">Oops! Foodie got a little dizzy 🌸 Try again!</div>`;
  }
  box.scrollTop = box.scrollHeight;
}
