"use strict";
const $ = (selector) => document.querySelector(selector);
const icons = {
  external: "M14 3h7v7M21 3 10 14M10 5H5a2 2 0 0 0-2 2v12q0 2 2 2h12q2 0 2-2v-5",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21q0-6 8-6t8 6",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6",
  calendar: "M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M8 3v4m8-4v4M3 10h18",
  map: "M20 10q0 5-8 12-8-7-8-12a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  grid: "M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z",
  list: "M3 5h1m4 0h13M3 12h1m4 0h13M3 19h1m4 0h13",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  group: "M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 21q0-6 8-6t8 6M17 4q6 4 0 8m2 4q3 1 3 5",
  plus: "M12 4v16M4 12h16",
  close: "M5 5l14 14M19 5 5 19",
};
function icon(name) {
  return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="${icons[name]}"/></svg>`;
}
document.querySelectorAll("[data-icon]").forEach((el) => (el.outerHTML = icon(el.dataset.icon)));

// Escape dynamic text before inserting it in HTML. Input values use DOM properties.
function escapeText(value) {
  const span = document.createElement("span");
  span.textContent = value;
  return span.innerHTML;
}
const modal = $("dialog");
const board = $("#events");
const pageSize = 6;
let offset = 0,
  version = 0,
  token = "",
  toastTimer,
  searchTimer;

function notify(message) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  toastTimer = setTimeout(() => ($("#toast").textContent = ""), 3800);
}

function setSession(value) {
  // Keep the credential in memory only. Refreshing the page signs out.
  token = value;
  $("#create").hidden = !token;
  $("#login").innerHTML = icon("user") + (token ? "Sign out" : "Organizer login");
}

async function api(path, method = "GET", data) {
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  let body = data;
  if (data && !(data instanceof URLSearchParams)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(data);
  }
  const response = await fetch(path, { method, headers, body });
  if (response.status === 204) return;
  const result = await response.json();
  if (response.ok) return result;
  if (response.status === 401 && token) {
    setSession("");
    modal.close();
    load();
    throw Error("Please sign in again.");
  }
  const detail = result.detail;
  throw Error(
    Array.isArray(detail) ? detail.map((e) => e.loc.at(-1) + " · " + e.msg).join(" ") : detail,
  );
}

function action(button, callback) {
  button.onclick = async (e) => {
    e.preventDefault();
    button.disabled = true;
    try {
      await callback();
    } catch (error) {
      if (modal.open) $("#error").textContent = error.message;
      else notify(error.message);
    } finally {
      button.disabled = false;
    }
  };
}

function dateText(day, options = { dateStyle: "full" }) {
  return new Date(day + "T12:00:00").toLocaleDateString("en-US", options);
}
function cover(event) {
  const choices = [
    [/launch|product|summit/i, "launch"],
    [/python|workshop|training|tech/i, "workshop"],
    [/trail|outdoor|retreat/i, "trail"],
    [/design|creative/i, "design"],
    [/sport|tournament|tennis/i, "sport"],
    [/coffee|lunch|social/i, "coffee"],
  ];
  return (choices.find(([pattern]) => pattern.test(event.title)) ||
    choices[event.id % choices.length])[1];
}
function info(event) {
  return `<p class="row">${icon("calendar")}${dateText(event.date)}</p>
    <p class="row">${icon("map")}${escapeText(event.location)}</p>`;
}
function card(event) {
  const left = event.max_capacity - event.registered_count;
  const label = left === 0 ? "Fully booked" : left + (left === 1 ? " seat left" : " seats left");
  const article = document.createElement("article");
  article.innerHTML = `<div class="cover"><img alt="" src="/static/art/${cover(event)}.svg">
    <time class="badge" datetime="${event.date}"><span>${dateText(event.date, { month: "short" })}</span>${event.date.slice(-2)}</time></div>
    <div class="body"><h3><button>${escapeText(event.title)}</button></h3>${info(event)}
    <div class="actions"><span class="row ${left ? "" : "full"}">${icon("group")}${label}</span>
    <button>${token ? "Manage" : left ? "Register" : "Details"} ${icon("arrow")}</button></div></div>`;
  article.querySelectorAll("button").forEach((button) => action(button, () => details(event.id)));
  return article;
}

async function load() {
  // A slower previous search should never replace a newer result.
  const current = ++version;
  const title = $("#search").value.trim(),
    day = $("#date").value;
  const params = new URLSearchParams({ skip: offset, limit: pageSize + 1 });
  if (title) params.set("title", title);
  if (day) params.set("date", day);
  $("#date-label").textContent = day ? dateText(day, { dateStyle: "medium" }) : "All dates";
  $("#reset").hidden = !(title || day);
  try {
    const events = await api("/events?" + params);
    if (version !== current) return;
    if (!events.length && offset) {
      offset -= pageSize;
      return load();
    }
    board.replaceChildren(...events.slice(0, pageSize).map(card));
    if (!events.length) {
      board.innerHTML =
        title || day
          ? '<div class="empty"><h2>No matches</h2><p>Try a different title or date.</p><button>Clear filters</button></div>'
          : '<div class="empty"><h2>No events yet</h2><p>Organizers can add the first event.</p><button></button></div>';
      const button = $(".empty button");
      if (title || day) button.onclick = clear;
      else {
        button.textContent = token ? "New event" : "Organizer login";
        button.onclick = () => (token ? edit() : signIn());
      }
    }
    $("#pages").hidden = offset === 0 && events.length <= pageSize;
    $("#pages span").textContent = "Page " + (offset / pageSize + 1);
    $("#prev").disabled = offset === 0;
    $("#next").disabled = events.length <= pageSize;
  } catch (error) {
    if (current !== version) return;
    $("#pages").hidden = true;
    board.innerHTML = '<div class="empty">Could not load events.<button>Retry</button></div>';
    $(".empty button").onclick = load;
  }
}

function show(heading, html) {
  $("#heading").textContent = heading;
  $("#content").innerHTML = html;
  $("#error").textContent = "";
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function form(label, callback) {
  const element = $("#content form");
  element.insertAdjacentHTML("beforeend", `<button class="primary">${label}</button>`);
  element.onsubmit = async (e) => {
    e.preventDefault();
    const submit = element.querySelector("button");
    if (submit.disabled) return;
    submit.disabled = true;
    $("#error").textContent = "";
    try {
      await callback(Object.fromEntries(new FormData(element)));
    } catch (error) {
      $("#error").textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  };
}
function done(message) {
  modal.close();
  notify(message);
  load();
}
function signIn() {
  show(
    "Organizer login",
    `<form>
    <label>Username<input name="username" required maxlength="64" autocomplete="username"></label>
    <label>Password<input name="password" type="password" required autocomplete="current-password"></label>
    </form>`,
  );
  form("Sign in", async (data) => {
    const result = await api("/auth/token", "POST", new URLSearchParams(data));
    setSession(result.access_token);
    done("Signed in as an organizer.");
  });
}

async function details(id) {
  const event = await api("/events/" + id);
  const left = event.max_capacity - event.registered_count;
  show(
    event.title,
    `${info(event)}<p>${escapeText(event.description)}</p>
    <b>${left ? left + " of " + event.max_capacity + " seats left" : "Fully booked"}</b>
    ${token ? '<div class="actions"><button id="roster" class="link">Registrations</button><button id="edit">Edit</button><button id="delete">Delete</button></div>' : ""}
    ${
      left
        ? `<form><p>Register for this event</p>
      <label>Full name<input name="employee_name" required maxlength="120" autocomplete="name"></label>
      <label>Work email<input type="email" name="employee_email" required maxlength="254" autocomplete="email"></label>
      </form>`
        : ""
    }`,
  );
  if (left)
    form("Confirm registration", async (data) => {
      const result = await api("/events/" + id + "/registrations", "POST", data);
      done("You're registered. Your registration ID is " + result.id + ".");
    });
  if (token) {
    action($("#roster"), () => roster(event));
    action($("#edit"), () => edit(event));
    action($("#delete"), () => {
      show(
        "Delete event?",
        `<p>This removes ${escapeText(event.title)} and all its registrations.</p>
        <div class="actions"><button id="back">Keep event</button><button class="danger">Delete event</button></div>`,
      );
      action($("#back"), () => details(id));
      action($(".danger"), async () => {
        await api("/events/" + id, "DELETE");
        done("Event deleted.");
      });
    });
  }
}

function edit(event) {
  show(
    event ? "Edit event" : "New event",
    `<form>
    <label>Title<input name="title" required maxlength="150"></label>
    <label>Description<textarea name="description" required rows="3" maxlength="3000"></textarea></label>
    <label>Date<input type="date" name="date" required></label>
    <label>Location<input name="location" required maxlength="200"></label>
    <label>Seat capacity<input name="max_capacity" type="number" required min="1" max="2147483647"></label>
    </form>`,
  );
  if (event) for (const field of $("form").elements) field.value = event[field.name];
  form(event ? "Save changes" : "Create event", async (data) => {
    data.max_capacity = Number(data.max_capacity);
    await api(event ? "/events/" + event.id : "/events", event ? "PUT" : "POST", data);
    if (!event) {
      $("#search").value = $("#date").value = "";
      offset = 0;
    }
    done(event ? "Changes saved." : "Event created.");
  });
}

async function roster(event, skip = 0) {
  const rows = await api(`/events/${event.id}/registrations?skip=${skip}&limit=6`);
  if (!rows.length && skip) return roster(event, skip - 5);
  show(
    "Registrations",
    `<p>${escapeText(event.title)}</p>
    <div id="people"></div><div class="actions"><button id="back" class="link">Event details</button>
    <button id="earlier">Previous</button><button id="later">Next</button></div>`,
  );
  if (!rows.length) $("#people").textContent = "No registrations yet.";
  for (const person of rows.slice(0, 5)) {
    const row = document.createElement("div");
    row.className = "person";
    row.innerHTML = `<div>${escapeText(person.employee_name)}<small>${escapeText(person.employee_email)}</small></div><button>Cancel</button>`;
    action(row.querySelector("button"), async () => {
      if (!confirm("Cancel the registration for " + person.employee_name + "?")) return;
      await api("/registrations/" + person.id, "DELETE");
      await Promise.all([roster(event, skip), load()]);
    });
    $("#people").append(row);
  }
  action($("#back"), () => details(event.id));
  $("#earlier").disabled = skip === 0;
  $("#later").disabled = rows.length <= 5;
  action($("#earlier"), () => roster(event, skip - 5));
  action($("#later"), () => roster(event, skip + 5));
}
function clear() {
  $("#search").value = $("#date").value = "";
  offset = 0;
  load();
}
$("#close").onclick = () => modal.close();
$("#login").onclick = () => {
  if (!token) return signIn();
  setSession("");
  done("Signed out.");
};
$("#create").onclick = () => edit();
$("#reset").onclick = clear;
$("#date").onchange = () => {
  offset = 0;
  load();
};
$("#search").oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    offset = 0;
    load();
  }, 220);
};
for (const mode of ["grid", "list"]) {
  $("#" + mode).onclick = () => {
    board.classList.toggle("list", mode === "list");
    $("#grid").setAttribute("aria-pressed", mode === "grid");
    $("#list").setAttribute("aria-pressed", mode === "list");
  };
}
for (const [key, delta] of [
  ["next", 1],
  ["prev", -1],
]) {
  $("#" + key).onclick = () => {
    offset += delta * pageSize;
    load();
    window.scrollTo(0, 0);
  };
}
load();
