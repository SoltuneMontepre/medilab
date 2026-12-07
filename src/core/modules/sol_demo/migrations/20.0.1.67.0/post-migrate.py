def migrate(cr, _version):
    # An in-house way whose method has no machine is timed by its own duration; without one its tests cannot be
    # scheduled and it is not offered, so the demo ways get the duration a new demo database gives them.
    cr.execute(
        """
        UPDATE medilab_parameter_method way
           SET duration_minutes = 60
          FROM ir_model_data data
         WHERE data.module = 'sol_demo'
           AND data.model = 'medilab.parameter.method'
           AND data.res_id = way.id
           AND way.subcontractor_id IS NULL
           AND COALESCE(way.duration_minutes, 0) = 0
           AND NOT EXISTS (SELECT 1 FROM medilab_machine_method link WHERE link.method_id = way.method_id)
        """
    )
