import threading
import time
import sqlite3
import queue
from app.data.db import get_connection

class TraductorFondo:
    def __init__(self, db_path):
        self.db_path = db_path
        self.cola_prioridad = queue.Queue()
        self.activo = False
        self.hilo = None
        # En la vida real, usaríamos deep-translator o argostranslate
        # from deep_translator import GoogleTranslator
        # self.translator = GoogleTranslator(source='en', target='es')

    def iniciar(self):
        if not self.activo:
            self.activo = True
            self.hilo = threading.Thread(target=self._worker, daemon=True)
            self.hilo.start()

    def detener(self):
        self.activo = False
        if self.hilo:
            self.hilo.join()

    def solicitar_traduccion_prioritaria(self, word_id, texto_ingles):
        """Si el usuario abre una tarjeta, esta palabra salta al inicio de la cola."""
        self.cola_prioridad.put((word_id, texto_ingles))

    def _traducir_texto(self, texto_en):
        """Llama a la API (simulado para evitar baneos aquí)."""
        if not texto_en:
            return ""
        # Simulación de llamada a red
        time.sleep(0.5) 
        # try:
        #     return self.translator.translate(texto_en)
        # except: return ""
        return f"[TR] {texto_en}"

    def _worker(self):
        # Necesitamos una conexión local al hilo
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        while self.activo:
            # 1. Revisar si hay traducciones prioritarias solicitadas por la UI
            if not self.cola_prioridad.empty():
                word_id, texto_en = self.cola_prioridad.get()
                traduccion = self._traducir_texto(texto_en)
                
                cursor.execute("""
                    UPDATE word 
                    SET significado_es = ?, fuente_es = 'traduccion_auto'
                    WHERE id = ?
                """, (traduccion, word_id))
                conn.commit()
                continue
            
            # 2. Si no hay prioritarias, buscar en lote (background batch)
            cursor.execute("""
                SELECT id, significado_en 
                FROM word 
                WHERE significado_es IS NULL AND significado_en != '' 
                LIMIT 5
            """)
            pendientes = cursor.fetchall()
            
            if not pendientes:
                time.sleep(2) # Todo está traducido, descansar
                continue
                
            for word_id, texto_en in pendientes:
                if not self.activo or not self.cola_prioridad.empty():
                    break # Salir si nos detienen o llega una prioritaria
                    
                traduccion = self._traducir_texto(texto_en)
                cursor.execute("""
                    UPDATE word 
                    SET significado_es = ?, fuente_es = 'traduccion_auto_fondo'
                    WHERE id = ?
                """, (traduccion, word_id))
            conn.commit()
