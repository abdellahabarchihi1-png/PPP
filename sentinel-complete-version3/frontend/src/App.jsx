// À AJOUTER AUX IMPORTS EXISTANTS
import { ToastContainer } from 'react-toastify';
import 'react-toastify/dist/ReactToastify.css';

function App() {
  return (
    <div className="app">
      {/* Tes routes et composants actuels (Sidebar, Main Content...) */}
      
      {/* Le conteneur de notifications configuré pour ton thème sombre */}
      <ToastContainer 
        position="top-right" 
        autoClose={5000} 
        theme="dark" 
        pauseOnHover 
        draggable
      />
    </div>
  );
}

export default App;