// app_login.js

// Import the functions you need from the SDKs
import { initializeApp } from "https://www.gstatic.com/firebasejs/10.7.1/firebase-app.js";
import {
  getAuth,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  onAuthStateChanged
} from "https://www.gstatic.com/firebasejs/10.7.1/firebase-auth.js";
import {
  getFirestore,
  doc,
  setDoc,
  getDoc
} from "https://www.gstatic.com/firebasejs/10.7.1/firebase-firestore.js";

const firebaseConfig = {
  apiKey: "AIzaSyDLDuaWPlQUpgesFxX_Wl-koxV1hmjg3Ys",
  authDomain: "mudrav2.firebaseapp.com",
  projectId: "mudrav2",
  storageBucket: "mudrav2.firebasestorage.app",
  messagingSenderId: "865117348632",
  appId: "1:865117348632:web:d119ee49844225e17cb46d"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
const auth = getAuth(app);
const db = getFirestore(app);

console.log("Firebase initialized");

// Global variable to store user UID
let GLOBAL_USER_UID = null;

// ---------------- REGISTRATION ----------------
const registerForm = document.getElementById("registerForm");

if (registerForm) {
  registerForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    const fullName = document.getElementById("fullName").value;
    const username = document.getElementById("username").value;
    const mobile = document.getElementById("mobile").value;
    const email = document.getElementById("regEmail").value;
    const password = document.getElementById("regPassword").value;
    const confirmPass = document.getElementById("confirmPassword").value;

    if (password !== confirmPass) {
      alert("Passwords do not match!");
      return;
    }

    try {
      // Create user in Firebase Auth
      const userCredential = await createUserWithEmailAndPassword(
        auth,
        email,
        password
      );
      const user = userCredential.user;

      // Save extra info in Firestore: users/<uid>
      await setDoc(doc(db, "users", user.uid), {
        fullName: fullName,
        username: username,
        mobile: mobile,
        email: email,
        createdAt: new Date()
      });

      alert("Account created successfully!");
      window.location.href = "/login"; // back to login
    } catch (error) {
      console.error("Error signing up:", error);
      alert("Error: " + error.message);
    }
  });
}

// ---------------- LOGIN ----------------
const loginForm = document.getElementById("loginForm");

if (loginForm) {
  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    const email = document.getElementById("loginEmail").value;
    const password = document.getElementById("loginPassword").value;

    try {
      await signInWithEmailAndPassword(auth, email, password);
      window.location.href = "/dashboard"; // redirect to welcome page
    } catch (error) {
      console.error("Error logging in:", error);
      alert("Invalid email or password");
    }
  });
}