from setuptools import find_packages, setup

package_name = 'cafeflow_core'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools', 'PyYAML'],
    zip_safe=True,
    maintainer='Mithun',
    maintainer_email='mithun@cafeflow.local',
    description='CaféFlow autonomous restaurant delivery orchestration package.',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'cafeflow_node = cafeflow_core.cafeflow_node:main',
            'cafeflow_cli = cafeflow_core.cli:main',
        ],
    },
)
