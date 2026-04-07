import React, { useState } from "react";
import axios from "axios";

function Chat() {

  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([]);

  const sendMessage = async () => {

    if (!message) return;

    const userMsg = { type: "user", text: message };
    setMessages((prev) => [...prev, userMsg]);

    try {

      const res = await axios.post("http://127.0.0.1:8000/chat", {
        query: message
      });

      let botMsg;

      // ✅ TEXT RESPONSE (aggregate)
      if (res.data.type === "text") {
        botMsg = {
          type: "bot",
          text: res.data.answer
        };
      }

      // ✅ TABLE RESPONSE
      else if (res.data.type === "table") {
        botMsg = {
          type: "table",
          text: res.data.query,   // show SQL (optional)
          table: res.data.data
        };
      }

      // ❌ ERROR RESPONSE
      else if (res.data.error) {
        botMsg = {
          type: "bot",
          text: res.data.error
        };
      }

      // ❗ FALLBACK
      else {
        botMsg = {
          type: "bot",
          text: "No response"
        };
      }

      setMessages((prev) => [...prev, botMsg]);

    } catch (err) {

      setMessages((prev) => [
        ...prev,
        { type: "bot", text: "Server error" }
      ]);
    }

    setMessage("");
  };

  return (
    <div className="chat-container">

      <div className="messages">

        {messages.map((msg, i) => (
          <div key={i} className={msg.type}>

            {/* USER MESSAGE */}
            {msg.type === "user" && <span>{msg.text}</span>}

            {/* BOT TEXT */}
            {msg.type === "bot" && <span>{msg.text}</span>}

            {/* TABLE OUTPUT */}
            {msg.type === "table" && (
              <div>
                <p style={{ fontWeight: "bold" }}>{msg.text}</p>

                <div style={{ overflowX: "auto" }}>
                  <table border="1" style={{ marginTop: "10px" }}>
                    <thead>
                      <tr>
                        {msg.table.columns.map((col, index) => (
                          <th key={index}>{col}</th>
                        ))}
                      </tr>
                    </thead>

                    <tbody>
                      {msg.table.rows.map((row, rowIndex) => (
                        <tr key={rowIndex}>
                          {row.map((cell, cellIndex) => (
                            <td key={cellIndex}>{cell}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>

                  </table>
                </div>
              </div>
            )}

          </div>
        ))}

      </div>

      <div className="input-box">
        <input
          type="text"
          placeholder="Ask your data question..."
          value={message}
          onChange={(e) => setMessage(e.target.value)}
        />

        <button onClick={sendMessage}>Send</button>
      </div>

    </div>
  );
}

export default Chat;