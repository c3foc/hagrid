
# hagrid

This is a software for merchandise sale at Chaos Communication Congress.

### Features

* Configure Products (Hoodie, Shirt, Zipper, ...) in various sizes (Fitted M, Unisex 5XL, ...) and design variants over multiple events.
* Display product availability in a public dashboard.
* Allow teams to apply for and edit their reservations.
* Let c3foc manage reservations.

### Design principles

* All Functionality should not require javascript to be enabled in the user's browser. Javascript is used for bootstrap's responsive menus on small screens and for some cosmetics.

### Setup

We use uv for package management. Install uv and run `uv sync` to install the dependencies.

#### Development

Setting up hagrid for local development is simple.

1. Copy `.env.example` to `.env` and adjust the settings as needed. The defaults should work for development.
2. Run `./manage.py migrate` to setup a test database.
3. Run `./manage.py devdata` to setup a default admin user (admin/admin) and some initial data).
4. Run `./manage.py runserver` to start the local development server.

#### Themes

Every event uses its own design. You can add new themes by creating a new folder in `hagrid/static/themes/` and adding a `theme.css` file. The theme can be selected in the admin interface after clicking "Autodiscover themes" or running the `discover_themes` management command. Active theme's css will be loaded in the base template. Additionally, you can overwrite some image assets by placing them in the theme folder. The following images can be overwritten:

- `c3foc-logo.svg`: Shown in the header of the dashboard.
- `tshirt-small.svg`: Shown as a placeholder when there's no product image.

Add the `|as_theme_static_path` filter to overwrite more images.


#### Development with Docker

To use the `docker` setup for hagrid you need `docker` or `podman` and
`docker-compose` or `podman-compose` installed on your machine.

1. Run `docker-compose up` to start the local development server.
2. Run `docker-compose exec web python ./manage.py migrate` to setup a test database.
3. Run `docker-compose exec web python ./manage.py createsuperuser` to setup a default admin user.

The first time `docker-compose up` is run it will build a docker image with all
dependencies installed. If you change the dependencies you need to rebuild the image
with `docker-compose build`.

#### Production

Make sure to adjust the following settings in a `.env` file for use in production. See `.env.example` for a template and https://django-environ.readthedocs.io/en/latest/index.html for documentation on value syntax.

* `ALLOWED_HOSTS`
* `DEBUG` (should be `False`)
* `SECRET_KEY` (should be random and secret, omit and the app creates a random secret and stores it in a file)
* `SITE_URL` (URL for building absolute links)
* `DATA_DIR` (where to store data like logs or user-uploaded content)
* `DATABASE_URL` for which DB to use.
* `DEFAULT_FROM_EMAIL` for sending emails (e.g. for password resets).
* `PUBLIC_DIR` for where to store public files (static and public media)
* `EMAIL_URL` for smtp settings
* `SERVER_EMAIL` for sender information
* `ADMINS` for whom to mail for admin notifications
* `CACHE_URL` for the default cache
* `EVENTSTREAM_REDIS` for the eventstream redis

hagrid requires an ASGI server like daphne to run. django-eventstreams requires some system to persist receivers (we use redis). You must use something like nginx to serve static and media files directly and proxy requests to the ASGI server. The files are stored in the data dir subdirectory `public`, under the paths `publicmedia/` and `static` respectively. 

Nginx must be configured for EventStream under the `/api/events/` route: 

```
location /api/event/ {
    proxy_pass # ......
    
    # Crucial for Server-Sent Events
    proxy_set_header Connection "";
    # Disable buffering to allow real-time streaming
    proxy_buffering off;
    proxy_cache off;
    # Increase timeouts for long-lived connections
    proxy_read_timeout 24h;
    proxy_send_timeout 24h;
}
```

Run `python3 manage.py migrate` to initialize the database.

Run `python3 manage.py collectstatic` to collect all static files into the `static.dist` folder, from where all files under `/static/` should be served from. Also, everything under `/media/` should point to the `MEDIA_ROOT` you configured. You probably want to use a webserver and uwsgi or something similar for the setup.

All configuration/management views are only visible to logged in superusers. Using `./manage.py createsuperuser`, create a new superuser and login on the webpage und `/admin/` to access the management views for initial setup.

##### uberspace

For a quick setup on uberspace 8:

1. Install daphne and hagrid (in a virtualenv).
2. As a folder for public data to be serverd by apache, create path `/var/www/virtual/<username>/hagrid/public` and softlink (`ln -s`) `/var/www/virtual/<username>/html` (or whatever your domain is) to the public dir.
3. Create a `~/var/data/hagrid` folder for data storage.
4. Create `~/.env` based on `.env.example` and adjust the settings as needed, especially `DATA_DIR` and `PUBLIC_DIR` to the ones created above.
5. Configure web backends to serve `/` under the port used by daphne (8000) and apache for `/static/` and `/media/`.
6. Run management commands to initialize the database and collect static files.
7. Run the following command to create the daemon: `uberspace service add hagrid "/home/<user>/.loca/bin/daphne -b 0.0.0.0 hagrid.asgi:application" --env ENV_PATH=".env" --workdir ~` 
8. Enable the service (`systemctl --user enable hagrid.service`) and adjust the service file to your needs.

### License

There is no statement yet on the license of this software, but please be aware that
the fonts distributed alongside this software (in `hagrid/static/fonts`) are
shipping with their own respective licenses.
