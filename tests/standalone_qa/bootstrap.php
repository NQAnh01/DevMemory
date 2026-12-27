<?php
require '/vendor/autoload.php';
$loader = new Composer\Autoload\ClassLoader();
$loader->addPsr4('App\\', '/work/src/app');
$loader->addPsr4('Tests\\', '/work/src/tests');
$loader->register();
$db = new Illuminate\Database\Capsule\Manager();
$db->addConnection(['driver' => 'sqlite', 'database' => ':memory:']);
$db->setAsGlobal();
$db->bootEloquent();
if ($db->getConnection()->getPdo()->getAttribute(PDO::ATTR_DRIVER_NAME) !== 'sqlite') {
    throw new RuntimeException('SQLite required');
}

// Boot a real framework container with an explicit allowlist of synthetic services.
// No project Kernel, dotenv loader, providers, filesystem cache or production transports.
$app = new Illuminate\Foundation\Application('/work/src');
$app->instance('env', 'testing');
$app->instance('config', new Illuminate\Config\Repository([
    'app' => ['env' => 'testing', 'debug' => false, 'timezone' => 'UTC'],
    'database' => ['default' => 'sqlite', 'connections' => [
        'sqlite' => ['driver' => 'sqlite', 'database' => ':memory:', 'prefix' => '']
    ]],
    'queue' => ['default' => 'sync', 'connections' => ['sync' => ['driver' => 'sync']]],
    'cache' => ['default' => 'array', 'stores' => ['array' => ['driver' => 'array']]],
]));
$app->instance('db', $db->getDatabaseManager());
$app->register(Illuminate\Bus\BusServiceProvider::class);
$app->register(Illuminate\Cache\CacheServiceProvider::class);
$db->setEventDispatcher($app['events']);
$db->bootEloquent();
Illuminate\Support\Facades\Facade::setFacadeApplication($app);
$app->instance('queue', new Illuminate\Support\Testing\Fakes\QueueFake($app));
$app->instance('mail.manager', new Illuminate\Support\Testing\Fakes\MailFake());
$app->instance('mailer', $app['mail.manager']);
$app->boot();
