import React from "react";
import Chat from "./Chat";
import Upload from "./Upload";
import "./App.css";

function App() {
  return (
    <div className="app">

      <h1 className="title">AI Chatbot</h1>

      {/* Upload Section */}
      <Upload />

      {/* Chat Section */}
      <Chat />

    </div>
  );
}

export default App;