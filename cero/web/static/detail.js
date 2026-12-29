const root = document.getElementById("steps");
JSON.parse(document.getElementById("trace").textContent).forEach((e) => CERO.add(root, e));
