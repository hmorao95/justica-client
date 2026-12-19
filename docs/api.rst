API reference
=============

Client
------

.. autoclass:: justica.JusticaClient
   :members: datasets, dataset, records, to_file
   :show-inheritance:
   :exclude-members: distribution, project_url, default_base_url,
           default_timeout, rate_limit, default_rate, throttle_key, retry_policy,
           logger, error_class, key_env, key_params, key_header, key_required,
           missing_key_message, response_encoding, default_cache_ttl,
           force_user_agent, announce_each_attempt, default_connect_timeout,
           rate_limits, session_headers, adapter_retry_args, retry_methods,
           adapter_raise_on_status, retry_class, refused_statuses,
           throttle_redirects, caller_session, key_repr_name,
           chain_transport_cause, session_user_agent, live_retry_policy,
           give_up_on_last, announce_retry_kinds

.. autodata:: justica.API_ROOT

.. autodata:: justica.RATE_LIMIT
   :no-value:

.. autodata:: justica.LANGUAGES

Datasets
--------

.. autoclass:: justica.DatasetInfo
   :members:

.. automodule:: justica.datasets

.. autodata:: justica.datasets.SHORTCUTS
   :no-value:

.. autoclass:: justica.datasets.Shortcut
   :exclude-members: dataset_id, description

.. autofunction:: justica.datasets.resolve

.. autofunction:: justica.models.dataset_id_of

Exceptions
----------

.. autoexception:: justica.JusticaError
   :show-inheritance:

.. autoexception:: justica.JusticaHTTPError
   :show-inheritance:

.. autoexception:: justica.DatasetNotFoundError
   :show-inheritance:

.. autoexception:: justica.BlockedError
   :show-inheritance:

Command line
------------

.. autofunction:: justica.cli.main

.. autofunction:: justica.cli.cli
