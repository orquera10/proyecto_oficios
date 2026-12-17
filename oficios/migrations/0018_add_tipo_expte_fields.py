from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('oficios', '0017_alter_movimientooficio_estado_anterior_and_more'),
    ]

    # 0001 ya crea tipo y expte, y 0003 modifica tipo. Conservar el nodo
    # para las bases existentes y las dependencias de 0019 y 0020.
    operations = []
