import React from "react";
import axios from "axios";

function Upload() {

  const uploadFile = async (event) => {

    const file = event.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append("file", file);

    try {
      await axios.post("http://127.0.0.1:8000/upload", formData);
      alert("CSV Uploaded Successfully!");
    } catch {
      alert("Upload Failed");
    }
  };

  return (
    <div className="upload-box">
      <input type="file" onChange={uploadFile} />
    </div>
  );
}

export default Upload;