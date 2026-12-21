import os

# El editor usa un proceso aparte para el trabajo pesado. En la mayoría de las pruebas se hace
# todo en el mismo proceso (más rápido); test_servidor.py prueba el proceso aparte.
os.environ.setdefault("DJB_SIN_PROCESO", "1")
